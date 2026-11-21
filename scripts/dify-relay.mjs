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
import http from 'node:http'
import net from 'node:net'
import os from 'node:os'

const UPSTREAM = process.env.DIFY_UPSTREAM || '192.1.80.109:33100'
const [UP_HOST, UP_PORT] = UPSTREAM.split(':')
const LISTEN_PORT = Number(process.argv[2] || UP_PORT)
const LISTEN_HOST = '0.0.0.0'

function listInterfaces() {
  const out = []
  for (const [name, list] of Object.entries(os.networkInterfaces())) {
    for (const item of list || []) {
      if (item.family === 'IPv4' && !item.internal) out.push({ name, ip: item.address })
    }
  }
  return out
}

/** 100.64.0.0/10 是 Tailscale 用的地址段，单独标出来，免得把局域网地址发给跨网的人。 */
function isTailscale(ip) {
  const [a, b] = ip.split('.').map(Number)
  return a === 100 && b >= 64 && b <= 127
}

function usableInterfaces() {
  // OpenVPN、TAP、VMware 这类虚拟网卡的地址对端连不上，列出来只会干扰判断
  const skip = /openvpn|vpn|tap|tun|wintun|vmware|virtualbox|hyper-v|vethernet/i
  return listInterfaces()
    .filter((item) => !skip.test(item.name))
    .sort((a, b) => Number(isTailscale(b.ip)) - Number(isTailscale(a.ip)))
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
    // 端口被占十有八九是上一次起的转发没关。先探一下，别让人白折腾
    const probe = http.get({ host: '127.0.0.1', port: LISTEN_PORT, path: '/', timeout: 2000 })
    probe.on('response', (res) => {
      res.resume()
      console.error(`端口 ${LISTEN_PORT} 上已经有服务在响应（HTTP ${res.statusCode}）。`)
      console.error('很可能就是之前起过一次的转发，那个窗口别关，直接用即可；要重开就先关掉旧窗口。')
      process.exit(0)
    })
    probe.on('timeout', () => probe.destroy(new Error('timeout')))
    probe.on('error', () => {
      console.error(`端口 ${LISTEN_PORT} 被其他程序占用。查是谁：`)
      console.error(`    netstat -ano | findstr :${LISTEN_PORT}`)
      console.error('  结束它（把 <PID> 换成上面最后一列的数字）：')
      console.error('    taskkill /PID <PID> /F')
      console.error(`  或换个端口：node scripts/dify-relay.mjs ${LISTEN_PORT + 1}`)
      console.error('  注意换端口后，组员机 .env 里的地址也要跟着改。')
      process.exit(1)
    })
  } else {
    console.error(`转发失败：${err.message}`)
    process.exit(1)
  }
})

server.listen(LISTEN_PORT, LISTEN_HOST, () => {
  console.log('')
  console.log(`Dify 转发已启动   0.0.0.0:${LISTEN_PORT} → ${UPSTREAM}`)
  // 哪个地址能用取决于对方怎么连过来：走 Tailscale 的对端填 100.x，同局域网填 192.168.x
  const addresses = usableInterfaces()
  if (addresses.length === 0) {
    console.log('  [注意] 未取到可用地址，检查网络或 Tailscale 是否已连接')
  }
  for (const { name, ip } of addresses) {
    const tag = isTailscale(ip) ? 'Tailscale，对端走 tailnet 时填这个' : `网卡「${name}」，同局域网时填这个`
    console.log(`  别的机器填    DIFY_BASE_URL=http://${ip}:${LISTEN_PORT}    （${tag}）`)
  }
  console.log('')
  console.log('前提：本机 VPN 已连上，且对方能 ping 通上面选中的那个地址（防火墙需放行该端口）。')
  console.log('按 Ctrl+C 停止。')
})
