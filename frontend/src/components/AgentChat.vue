<script setup lang="ts">
/**
 * 仓库助手对话面板（抽屉内使用）。
 *
 * 交互只有一条链路：说一句话 → 后端调 Dify 解析 → 需要写库时先出确认单 →
 * 点「确认执行」后端才真正建单。确认这一步刻意做成按钮，不让模型自己决定。
 *
 * 消息里的文本由模型生成，渲染前先转义，只放行加粗、行内代码与代码块，
 * 不直接 v-html 原始字符串。
 */
import { computed, nextTick, ref } from 'vue'
import { agentApi } from '../api'
import { chatStream } from '../api/agentStream'

defineEmits<{ (e: 'close'): void }>()

interface PlanShape {
  intent?: string
  material_code?: string
  material_name?: string
  unit?: string
  qty?: number
  unit_price?: number
  amount?: number
  warehouse_name?: string
  in_type?: string
  supplier?: string
  out_type?: string
  project_name?: string
  from_warehouse_name?: string
  to_warehouse_name?: string
  reason?: string
  remark?: string
  summary?: string
}

interface Message {
  id: number
  role: 'user' | 'assistant'
  text: string
  action?: string
  plan?: PlanShape
  rows?: Record<string, any>[]
  failed?: boolean
  handled?: boolean
  /** 正在流式接收：气泡里显示进度小字与光标 */
  streaming?: boolean
  /** 当前阶段文案：优先用后端报的节点名，没有就轮播安慰句 */
  stage?: string
  time: string
}

const TYPE_LABEL: Record<string, string> = {
  purchase: '采购入库',
  return: '退料入库',
  surplus: '盘盈入库',
  other: '其他',
  project: '项目领用',
  scrap: '报废出库',
  loss: '盘亏出库',
  allocate: '内部调拨',
}

const messages = ref<Message[]>([])
const draft = ref('')
const sending = ref(false)
const conversationId = ref('')
const scroller = ref<HTMLElement | null>(null)
let seq = 0

const suggestions = [
  '中心材料库现在还有多少水泥？',
  '帮我入库10吨螺纹钢筋HRB400 φ12到中心材料库',
  '把5吨水泥从中心材料库移到一号线现场库',
  '从中心材料库给一号线土建三标领3吨水泥',
]

const isEmpty = computed(() => messages.value.length === 0)

function now() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function escapeHtml(text: string) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

/** 极简 markdown：只认加粗、行内代码、代码块，够用且不会有注入面。 */
function formatText(text: string) {
  const parts = escapeHtml(text || '').split(/```(?:\w+)?\n?([\s\S]*?)```/g)
  return parts
    .map((chunk, index) =>
      index % 2 === 1
        ? `<pre class="code">${chunk.trim()}</pre>`
        : chunk
            .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
            .replace(/`([^`]+)`/g, '<code>$1</code>')
            .replace(/\n/g, '<br>'),
    )
    .join('')
}

function scrollToBottom() {
  nextTick(() => {
    const el = scroller.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function push(message: Omit<Message, 'id' | 'time'>): Message {
  messages.value.push({ ...message, id: ++seq, time: now() })
  scrollToBottom()
  // 返回数组里的那一份（已被 reactive 包装），后续流式改动才能触发渲染
  return messages.value[messages.value.length - 1]
}

/** 等模型首个字之前，用这几句轮播填住空白；后端一旦报真实节点就停掉。 */
const COMFORT_LINES = [
  '正在读懂你的意思…',
  '正在翻材料清单…',
  '正在比对手头的库存…',
  '慢一点，结果才准…',
  '就快好了…',
]

let comfortTimer: ReturnType<typeof setInterval> | null = null
let comfortIndex = 0
let comfortTarget: Message | null = null

function startComfort(message: Message) {
  stopComfort()
  comfortTarget = message
  comfortIndex = 0
  message.stage = COMFORT_LINES[0]
  comfortTimer = setInterval(() => {
    if (!comfortTarget) return
    comfortIndex = (comfortIndex + 1) % COMFORT_LINES.length
    comfortTarget.stage = COMFORT_LINES[comfortIndex]
  }, 2600)
}

function stopComfort() {
  if (comfortTimer) {
    clearInterval(comfortTimer)
    comfortTimer = null
  }
  comfortTarget = null
}

function planRows(plan: PlanShape) {
  const rows: Array<[string, string]> = []
  const material = [plan.material_name, plan.material_code].filter(Boolean).join(' ｜ ')
  if (material) rows.push(['材料', material])
  if (plan.qty != null) rows.push(['数量', `${plan.qty} ${plan.unit || ''}`.trim()])
  const intent = plan.intent
  if (intent === 'transfer') {
    rows.push(['移出仓库', plan.from_warehouse_name || '-'])
    rows.push(['移入仓库', plan.to_warehouse_name || '-'])
    if (plan.reason) rows.push(['移库原因', TYPE_LABEL[plan.reason] || plan.reason])
  } else {
    rows.push([intent === 'inbound' ? '收货仓库' : '出库仓库', plan.warehouse_name || '-'])
    if (intent === 'inbound') {
      if (plan.in_type) rows.push(['入库类型', TYPE_LABEL[plan.in_type] || plan.in_type])
      if (plan.supplier) rows.push(['供应商', plan.supplier])
    } else {
      if (plan.out_type) rows.push(['出库类型', TYPE_LABEL[plan.out_type] || plan.out_type])
      if (plan.project_name) rows.push(['领用项目', plan.project_name])
    }
  }
  if (plan.amount) rows.push(['金额', `¥ ${plan.amount}`])
  return rows
}

function columnsOf(rows: Record<string, any>[]) {
  if (!rows.length) return []
  return Object.keys(rows[0]).slice(0, 5)
}

/** 把后端结果落到消息上。流式正常结束与回退到一次性接口，都走这里。 */
function applyResult(msg: Message, res: any) {
  if (res?.conversation_id) conversationId.value = res.conversation_id
  msg.action = res?.action
  msg.plan = res?.plan
  msg.rows = res?.rows
  msg.failed = res?.ok === false
  // 后端的 reply 比流式到的那段更完整（执行成功时会补上单号与库存变化）
  if (res?.reply) msg.text = res.reply
  else if (!msg.text && res?.message) msg.text = res.message
}

async function send(text: string) {
  const content = text.trim()
  if (!content || sending.value) return

  push({ role: 'user', text: content })
  draft.value = ''
  sending.value = true
  scrollToBottom()

  // 已有确认单的，用户一点就走「确认/取消」，把那张单子标记为已处理
  const pending = [...messages.value].reverse().find((m) => m.action === 'confirm' && !m.handled)
  if (pending) pending.handled = true

  const msg = push({ role: 'assistant', text: '', streaming: true })
  startComfort(msg)

  try {
    await chatStream(
      { message: content, conversation_id: conversationId.value || undefined },
      {
        onStage: (label) => {
          // 真实节点进度到了，停掉安慰句，避免两套说法打架
          stopComfort()
          msg.stage = label
        },
        onDelta: (piece) => {
          msg.text += piece
          scrollToBottom()
        },
        onFinal: (data) => applyResult(msg, data),
      },
    )
  } catch (err: any) {
    // 流式通道不可用（旧后端、反向代理不支持 SSE）时退回一次性接口，别让人白等
    try {
      const res = await agentApi.chat({
        message: content,
        conversation_id: conversationId.value || undefined,
      })
      applyResult(msg, res)
    } catch (fallbackErr: any) {
      msg.failed = true
      msg.text = msg.text || err?.message || fallbackErr?.message || '请求失败，请稍后重试'
    }
  } finally {
    stopComfort()
    msg.streaming = false
    msg.stage = ''
    if (!msg.text) msg.text = '（没有返回内容）'
    sending.value = false
    scrollToBottom()
  }
}

function onEnter(event: KeyboardEvent) {
  if (event.shiftKey) return
  event.preventDefault()
  send(draft.value)
}
</script>

<template>
  <div class="agent-panel">
    <header class="agent-head">
      <div class="agent-avatar">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6">
          <rect x="4" y="7.5" width="16" height="12" rx="3.5" />
          <path d="M12 3.5v4" />
          <circle cx="9" cy="13" r="1.3" fill="currentColor" stroke="none" />
          <circle cx="15" cy="13" r="1.3" fill="currentColor" stroke="none" />
          <path d="M9.5 16.5h5" />
        </svg>
      </div>
      <div class="agent-title">
        <strong>仓库助手</strong>
        <span>说一句话完成入库、出库、移库与查询</span>
      </div>
      <button class="agent-close" title="关闭" @click="$emit('close')">✕</button>
    </header>

    <div ref="scroller" class="agent-body">
      <div v-if="isEmpty" class="agent-empty">
        <p class="tip">可以这样问我：</p>
        <button v-for="item in suggestions" :key="item" class="chip" @click="send(item)">
          {{ item }}
        </button>
        <p class="note">涉及写数据时，我会先给你一张确认单，点「确认执行」才会真正动库存。</p>
      </div>

      <div v-for="msg in messages" :key="msg.id" class="row" :class="msg.role">
        <div class="bubble" :class="{ failed: msg.failed, streaming: msg.streaming }">
          <div v-if="msg.text" class="text" v-html="formatText(msg.text)" />

          <div v-if="msg.streaming" class="stage">
            <i class="pulse" />
            <span>{{ msg.stage || '正在处理…' }}</span>
          </div>

          <div v-if="msg.action === 'confirm' && msg.plan" class="confirm-card">
            <table class="plan">
              <tbody>
                <tr v-for="row in planRows(msg.plan)" :key="row[0]">
                  <th>{{ row[0] }}</th>
                  <td>{{ row[1] }}</td>
                </tr>
              </tbody>
            </table>
            <div v-if="!msg.handled" class="confirm-actions">
              <el-button size="small" @click="send('算了不改了')">取消</el-button>
              <el-button size="small" type="primary" @click="send('确认')">确认执行</el-button>
            </div>
            <p v-else class="handled">已提交</p>
          </div>

          <div v-if="msg.rows && msg.rows.length" class="result">
            <el-table :data="msg.rows" size="small" border max-height="220">
              <el-table-column
                v-for="key in columnsOf(msg.rows)"
                :key="key"
                :prop="key"
                :label="key"
                show-overflow-tooltip
              />
            </el-table>
          </div>

          <span class="time">{{ msg.time }}</span>
        </div>
      </div>
    </div>

    <footer class="agent-foot">
      <el-input
        v-model="draft"
        type="textarea"
        :rows="1"
        :autosize="{ minRows: 1, maxRows: 4 }"
        resize="none"
        placeholder="例如：把 5 吨水泥从中心材料库移到一号线现场库"
        @keydown.enter="onEnter"
      />
      <el-button type="primary" :loading="sending" :disabled="!draft.trim()" @click="send(draft)">
        发送
      </el-button>
    </footer>
  </div>
</template>

<style scoped>
.agent-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--ct-bg-page);
}

.agent-head {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  background: #fff;
  border-bottom: 0.5px solid var(--ct-split);
}

.agent-avatar {
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: 10px;
  background: var(--ct-primary-light);
  color: var(--ct-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}

.agent-title {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}

.agent-title strong {
  font-size: 14px;
  font-weight: 500;
  color: var(--ct-text-1);
}

.agent-title span {
  font-size: 11px;
  color: var(--ct-text-4);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-close {
  border: none;
  background: transparent;
  color: var(--ct-text-4);
  font-size: 13px;
  cursor: pointer;
  padding: 4px;
  line-height: 1;
}

.agent-close:hover {
  color: var(--ct-text-2);
}

.agent-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 14px 8px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.agent-empty {
  padding: 8px 4px;
}

.agent-empty .tip {
  font-size: 12px;
  color: var(--ct-text-3);
  margin: 0 0 10px;
}

.chip {
  display: block;
  width: 100%;
  text-align: left;
  margin-bottom: 8px;
  padding: 9px 12px;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--ct-text-2);
  background: #fff;
  border: 0.5px solid var(--ct-split);
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.chip:hover {
  border-color: var(--ct-primary-disabled);
  color: var(--ct-primary);
}

.agent-empty .note {
  margin: 12px 0 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--ct-text-4);
}

.row {
  display: flex;
}

.row.user {
  justify-content: flex-end;
}

.bubble {
  max-width: 86%;
  padding: 10px 12px 8px;
  border-radius: 12px;
  background: #fff;
  border: 0.5px solid var(--ct-split);
  font-size: 13px;
  line-height: 1.65;
  color: var(--ct-text-1);
  word-break: break-word;
}

.row.user .bubble {
  background: var(--ct-primary);
  border-color: var(--ct-primary);
  color: #fff;
}

.bubble.failed {
  border-color: rgba(226, 29, 29, 0.35);
  background: var(--ct-danger-bg);
}

.bubble :deep(.code) {
  margin: 6px 0;
  padding: 8px 10px;
  background: var(--ct-bg-block);
  border-radius: var(--ct-radius-sm);
  font-family: Consolas, Monaco, monospace;
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ct-text-2);
  overflow-x: auto;
  white-space: pre-wrap;
}

.bubble :deep(code) {
  padding: 1px 4px;
  background: var(--ct-bg-block);
  border-radius: 3px;
  font-size: 12px;
}

.row.user .bubble :deep(code) {
  background: rgba(255, 255, 255, 0.18);
  color: #fff;
}

.time {
  display: block;
  margin-top: 4px;
  font-size: 10px;
  color: var(--ct-text-4);
  text-align: right;
}

.row.user .time {
  color: rgba(255, 255, 255, 0.7);
}

.confirm-card {
  margin-top: 8px;
  padding: 10px;
  border-radius: var(--ct-radius);
  background: var(--ct-bg-page);
  border: 0.5px solid var(--ct-split);
}

.plan {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.plan th {
  width: 72px;
  padding: 4px 0;
  text-align: left;
  font-weight: 400;
  color: var(--ct-text-3);
  vertical-align: top;
}

.plan td {
  padding: 4px 0;
  color: var(--ct-text-1);
}

.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}

.handled {
  margin: 8px 0 0;
  font-size: 11px;
  color: var(--ct-text-4);
  text-align: right;
}

.result {
  margin-top: 8px;
}

/* 流式接收中：气泡留出最小宽度，避免只有一个进度点时空成一条细线 */
.bubble.streaming {
  min-width: 172px;
}

/* 正文末尾的光标，让人知道字还在往外走 */
.bubble.streaming .text::after {
  content: '';
  display: inline-block;
  width: 2px;
  height: 12px;
  margin-left: 2px;
  vertical-align: -2px;
  background: var(--ct-primary);
  animation: caret 1s steps(2, start) infinite;
}

@keyframes caret {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0;
  }
}

/* 阶段小字：真实节点进度优先，没有则轮播安慰句 */
.stage {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--ct-text-4);
}

.pulse {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: var(--ct-primary);
  animation: blink 1.2s infinite ease-in-out;
}

@keyframes blink {
  0%,
  80%,
  100% {
    opacity: 0.25;
  }
  40% {
    opacity: 1;
  }
}

.agent-foot {
  flex: none;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 10px 12px 12px;
  background: #fff;
  border-top: 0.5px solid var(--ct-split);
}

.agent-foot :deep(.el-textarea__inner) {
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.6;
  padding: 8px 10px;
  box-shadow: none;
}
</style>
