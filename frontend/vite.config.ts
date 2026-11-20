import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // 监听全部网卡，局域网内其他设备才能访问；只写 127.0.0.1 时外部必然打不开
    host: '0.0.0.0',
    port: 5173,
    // 默认只放行 localhost 与 IP。用 Tailscale 的 MagicDNS 域名
    // （xxx.ts.net）访问时会被判定为非法 Host 并返回 Blocked request，
    // 这里显式放行整段 ts.net。IP 访问本来就不受此限制。
    allowedHosts: ['.ts.net'],
    proxy: {
      // 前端一律请求相对路径 /api，由代理转发到后端。
      // 这样别人用自己的地址打开页面时也不会指向他自己的 localhost。
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  // 远程演示用生产构建产物：开发模式下浏览器要按需请求几百个模块，
  // 一旦对方走 DERP 中继（单次往返几百毫秒），页面就会等到超时。
  // 构建后首屏只有 index.html + 少量 JS/CSS，请求数从数百降到个位数。
  preview: {
    host: '0.0.0.0',
    port: 4173,
    allowedHosts: ['.ts.net'],
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
