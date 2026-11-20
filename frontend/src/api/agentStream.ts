/**
 * 对话的流式客户端。
 *
 * 为什么不走 axios：axios 在浏览器里是 XHR，拿不到 ReadableStream，只能等
 * 整个响应回来，流式就退化成"最后一整块出现"。这里直接用 fetch + 手工解析
 * SSE（每帧 `event: xxx\ndata: {...}\n\n`），逐帧回调给界面。
 */
import { TOKEN_KEY } from './token'

export interface ChatStreamHandlers {
  /** 后端报的节点进度，例如"正在理解你的意思" */
  onStage?: (label: string) => void
  /** 正文增量 */
  onDelta?: (text: string) => void
  /** 收尾结果，结构与 /api/agent/chat 一致 */
  onFinal?: (data: any) => void
}

interface Frame {
  event: string
  data: any
}

function parseFrame(block: string): Frame {
  let event = 'message'
  const dataLines: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
  }
  const raw = dataLines.join('\n')
  if (!raw) return { event, data: {} }
  try {
    return { event, data: JSON.parse(raw) }
  } catch {
    return { event, data: {} }
  }
}

export async function chatStream(
  payload: { message: string; conversation_id?: string },
  handlers: ChatStreamHandlers,
): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY)
  const resp = await fetch('/api/agent/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  })

  if (!resp.ok || !resp.body) {
    // 401 与后端自身异常都走这里，交给调用方决定是提示还是回退
    throw new Error(`对话请求失败（${resp.status}）`)
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finished = false

  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      let cut = buffer.indexOf('\n\n')
      while (cut >= 0) {
        const block = buffer.slice(0, cut)
        buffer = buffer.slice(cut + 2)
        const frame = parseFrame(block)

        if (frame.event === 'stage') {
          if (frame.data?.label) handlers.onStage?.(String(frame.data.label))
        } else if (frame.event === 'delta') {
          if (frame.data?.text) handlers.onDelta?.(String(frame.data.text))
        } else if (frame.event === 'final') {
          finished = true
          handlers.onFinal?.(frame.data)
        } else if (frame.event === 'error') {
          throw new Error(frame.data?.message || '对话服务返回异常')
        }
        cut = buffer.indexOf('\n\n')
      }
    }
  } finally {
    // 中途抛错时把连接收掉，避免后端继续跑一次没人要的对话
    reader.cancel().catch(() => {})
  }

  if (!finished) throw new Error('对话提前中断，请再说一次')
}
