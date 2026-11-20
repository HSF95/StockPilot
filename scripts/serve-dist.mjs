// 演示用静态服务器：静态资源 gzip/brotli 压缩 + /api 反向代理 + SPA 回退
// 用法：node scripts/serve-dist.mjs [port]，默认 4174
// 相比 vite preview（不压缩），首屏传输量约降到 1/3，适合高延迟链路演示
import http from 'node:http'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { extname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gzipSync, brotliCompressSync, constants as zc } from 'node:zlib'

const __dirname = fileURLToPath(new URL('.', import.meta.url))
const ROOT = resolve(__dirname, '../frontend/dist')
const PORT = Number(process.argv[2] || 4174)
const API_HOST = '127.0.0.1'
const API_PORT = 8000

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

server.listen(PORT, '0.0.0.0', () => {
  console.log(`serve-dist 已启动: http://0.0.0.0:${PORT}  (静态根目录 ${ROOT})`)
})
