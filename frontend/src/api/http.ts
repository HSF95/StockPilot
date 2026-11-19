/**
 * 统一请求层。
 *
 * 约定：
 * - 请求一律走相对路径 /api，由 Vite 代理转发到后端。这样别人用自己的地址
 *   打开页面时，请求不会指向他自己电脑的 localhost。
 * - 响应拦截器直接把 data 返回，页面里不用再写 res.data。
 * - 失败一律弹 message。后端错误体为 { code, message, detail }，提示直接取
 *   message；401 单独处理，清凭证并回登录页，避免每个页面各写一遍。
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { TOKEN_KEY, USER_KEY } from './token'

const instance = axios.create({
  baseURL: '/api',
  timeout: 20000,
})

instance.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let redirecting = false

instance.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const status = error.response?.status
    const body = error.response?.data
    const message =
      body?.message ||
      (status ? `请求失败（${status}）` : '网络异常，请确认后端服务已启动')
    // 登录页需要自己渲染错误文案，不弹全局提示，也不触发跳转逻辑
    const quiet = Boolean(error.config?.skipErrorToast)

    if (status === 401 && !quiet) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      if (!redirecting && window.location.pathname !== '/login') {
        redirecting = true
        // 保留原地址，登录后能回到被打断的页面
        const back = encodeURIComponent(window.location.pathname + window.location.search)
        window.location.href = `/login?redirect=${back}`
      }
    } else if (!quiet) {
      ElMessage.error(message)
    }
    const wrapped = new Error(message) as Error & { status?: number }
    wrapped.status = status
    return Promise.reject(wrapped)
  },
)

/** 仅用于需要跳过全局错误提示的场景，例如登录页自己渲染错误文案。 */
export const silent = { error: false }

export default instance
