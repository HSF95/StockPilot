// Dify 端口转发：给"没有 VPN、连不上 192.1.80.109"的机器用。
//
// 场景：Dify 在 192.1.80.109:33100，只有本机（连着 OpenVPN）可达。演示时后端
// 若跑在别人的笔记本上，那台机器直连 Dify 必然超时。在本机起一个 TCP 转发，
// 别人把 DIFY_BASE_URL 指到本机的局域网地址即可，Dify 侧无需任何改动。
//
// 用法（在本机、VPN 已连上的情况下）：
//   node scripts/dify-relay.mjs                  # 监听 0.0.0.0:33100
//   node scripts/dify-relay.mjs 13310            # 换本机端口
//   DIFY_UPSTREAM=192.1.80.109:33100 node scripts/dify-relay.mjs
//
// 这是纯 TCP 转发，不解析 HTTP，SSE 流式响应原样透传。
import net from 'node:net'
import os from 'node:os'

const UPSTREAM = process.env.DIFY_UPSTREAM || '192.1.80.109:33100'
const [UP_HOST, UP_PORT] = UPSTREAM.split(':')
const LISTEN_PORT = Number(process.argv[2] || UP_PORT)
const LISTEN_HOST = '0.0.0.0'

function lanAddresses() {
  const out = []
  for (const list of Object.values(os.networkInterfaces())) {
    for (const item of list || []) {
      if (item.family === 'IPv4' && !item.internal) out.push(item.address)
    }
  }
  return out
}

/** 一条连接 = 一对 socket，任一方向断开就把另一方向也关掉，避免句柄泄漏。 */
const server = net.createServer((client) => {
  const peer = `${client.remoteAddress}:${client.remotePort}`
  const upstream = net.connect({ host: UP_HOST, port: Number(UP_PORT) })
  let closed = false

  const shutdown = (reason) => {
    if (closed) return
    closed = true
    client.destroy()
    upstream.destroy()
    console.log(`  [断开] ${peer}（${reason}）`)
  }

  upstream.on('connect', () => {
    console.log(`  [转发] ${peer} → ${UPSTREAM}`)
    client.pipe(upstream)
    upstream.pipe(client)
  })
  client.on('error', (err) => shutdown(`客户端 ${err.code || err.message}`))
  upstream.on('error', (err) => shutdown(`上游 ${err.code || err.message}`))
  client.on('close', () => shutdown('客户端关闭'))
  upstream.on('close', () => shutdown('上游关闭'))
})

server.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    console.error(`端口 ${LISTEN_PORT} 已被占用，换一个：node scripts/dify-relay.mjs 13310`)
  } else {
    console.error(`转发失败：${err.message}`)
  }
  process.exit(1)
})

server.listen(LISTEN_PORT, LISTEN_HOST, () => {
  console.log('')
  console.log(`Dify 转发已启动   0.0.0.0:${LISTEN_PORT} → ${UPSTREAM}`)
  for (const ip of lanAddresses()) {
    console.log(`  别的机器填    DIFY_BASE_URL=http://${ip}:${LISTEN_PORT}`)
  }
  console.log('')
  console.log('前提：本机 VPN 已连上，且对方能 ping 通上面这个地址（防火墙需放行该端口）。')
  console.log('按 Ctrl+C 停止。')
})
