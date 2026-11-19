import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // 监听全部网卡，局域网内其他设备才能访问；只写 127.0.0.1 时外部必然打不开
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      // 前端一律请求相对路径 /api，由代理转发到后端。
      // 这样别人用自己的地址打开页面时也不会指向他自己的 localhost。
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
