// 演示用静态服务器：静态资源 gzip/brotli 压缩 + /api 反向代理 + SPA 回退
// 用法：node scripts/serve-dist.mjs [port]，默认 4174
// 相比 vite preview（不压缩），首屏传输量约降到 1/3，适合高延迟链路演示
//
// 多人演示时前端与后端可以不在同一台机器上：
//   API_HOST=192.168.11.9 API_PORT=8000 node scripts/serve-dist.mjs 5173
// 这样浏览器只连本机（同源，无跨域），/api 由本机转给另一台机器上的后端。
import http from 'node:http'
import os from 'node:os'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { extname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gzipSync, brotliCompressSync, constants as zc } from 'node:zlib'

const __dirname = fileURLToPath(new URL('.', import.meta.url))
const ROOT = resolve(__dirname, '../frontend/dist')
const PORT = Number(process.argv[2] || 4174)
// 后端默认在本机；跨机演示时用环境变量指到跑后端的那台机器
const API_HOST = process.env.API_HOST || '127.0.0.1'
const API_PORT = Number(process.env.API_PORT || 8000)

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  // OCR 核心是 wasm，缺这个 MIME 会让 instantiateStreaming 被浏览器拒绝，
  // tesseract 只能回退到 arrayBuffer 再编译（多一次全量请求，慢约 1 秒）。
  '.wasm': 'application/wasm',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff'
}
const COMPRESSIBLE = new Set(['.html', '.js', '.mjs', '.css', '.json', '.svg'])
const cache = new Map()

function load(absPath) {
  if (cache.has(absPath)) return cache.get(absPath)
  const raw = readFileSync(absPath)
  const ext = extname(absPath).toLowerCase()
  const entry = { raw, gzip: null, br: null, mime: MIME[ext] || 'application/octet-stream' }
  if (COMPRESSIBLE.has(ext) && raw.length > 1024) {
    entry.gzip = gzipSync(raw, { level: 9 })
    try {
      entry.br = brotliCompressSync(raw, {
        params: { [zc.BROTLI_PARAM_QUALITY]: 9, [zc.BROTLI_PARAM_SIZE_HINT]: raw.length }
      })
    } catch {
      entry.br = null
    }
  }
  cache.set(absPath, entry)
  return entry
}

function sendFile(req, res, absPath, status = 200) {
  const entry = load(absPath)
  const accept = String(req.headers['accept-encoding'] || '')
  let body = entry.raw
  let encoding = null
  if (entry.br && /\bbr\b/.test(accept)) {
    body = entry.br
    encoding = 'br'
  } else if (entry.gzip && /\bgzip\b/.test(accept)) {
    body = entry.gzip
    encoding = 'gzip'
  }
  const headers = {
    'Content-Type': entry.mime,
    'Content-Length': body.length,
    Vary: 'Accept-Encoding',
    'Cache-Control': absPath.includes('assets')
      ? 'public, max-age=31536000, immutable'
      : 'no-cache'
  }
  if (encoding) headers['Content-Encoding'] = encoding
  res.writeHead(status, headers)
  res.end(req.method === 'HEAD' ? undefined : body)
}

function proxyApi(req, res) {
  const upstream = http.request(
    {
      host: API_HOST,
      port: API_PORT,
      method: req.method,
      path: req.url,
      headers: { ...req.headers, host: `${API_HOST}:${API_PORT}` }
    },
    (up) => {
      res.writeHead(up.statusCode || 502, up.headers)
      up.pipe(res)
    }
  )
  upstream.on('error', (err) => {
    res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' })
    res.end(JSON.stringify({ code: 'BAD_GATEWAY', message: `后端未响应: ${err.message}` }))
  })
  req.pipe(upstream)
}

const server = http.createServer((req, res) => {
  const url = decodeURIComponent((req.url || '/').split('?')[0])

  if (url.startsWith('/api')) return proxyApi(req, res)

  const absPath = join(ROOT, url === '/' ? 'index.html' : url)
  if (!absPath.startsWith(ROOT)) {
    res.writeHead(403).end('forbidden')
    return
  }
  if (existsSync(absPath) && statSync(absPath).isFile()) return sendFile(req, res, absPath)
  if (!extname(url)) return sendFile(req, res, join(ROOT, 'index.html'))
  res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }).end('not found')
})

if (!existsSync(ROOT)) {
  console.error(`未找到构建产物：${ROOT}，请先执行 npm run build`)
  process.exit(1)
}

/** 列出本机非回环 IPv4，方便直接把地址念给学员。 */
function lanAddresses() {
  const out = []
  for (const list of Object.values(os.networkInterfaces())) {
    for (const item of list || []) {
      if (item.family === 'IPv4' && !item.internal) out.push(item.address)
    }
  }
  return out
}

server.listen(PORT, '0.0.0.0', () => {
  const ips = lanAddresses()
  console.log('')
  console.log(`serve-dist 已启动，静态根目录 ${ROOT}`)
  console.log(`  本机打开   http://localhost:${PORT}`)
  for (const ip of ips) console.log(`  学员打开   http://${ip}:${PORT}`)
  console.log(`  后端来源   http://${API_HOST}:${API_PORT}（/api 由本机转发）`)
  if (ips.length === 0) {
    console.log('  [注意] 未取到局域网地址，可能是没连网或网卡未启用')
  }

  // 启动即探一次后端，避免演示开始后才发现代理指向的机器不通
  const probe = http.get(
    { host: API_HOST, port: API_PORT, path: '/api/health', timeout: 3000 },
    (res) => {
      res.resume()
      if (res.statusCode === 200) {
        console.log('  [自检] 后端连通\n')
      } else {
        console.log(`  [自检] 后端返回 ${res.statusCode}，请确认地址是否正确\n`)
      }
    }
  )
  probe.on('timeout', () => probe.destroy(new Error('timeout')))
  probe.on('error', (err) => {
    console.log(`  [自检] 连不上后端 ${API_HOST}:${API_PORT}（${err.message}）`)
    console.log('         页面会正常打开，但登录和所有接口都会失败\n')
  })
})
