import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '../api'
import { TOKEN_KEY, USER_KEY } from '../api/token'

export interface CurrentUser {
  id: number
  username: string
  display_name: string
  role: string
  status: number
}

function readUser(): CurrentUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as CurrentUser) : null
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref<CurrentUser | null>(readUser())

  const isLogin = computed(() => Boolean(token.value))
  const isAdmin = computed(() => user.value?.role === 'admin')
  const displayName = computed(() => user.value?.display_name || user.value?.username || '未登录')
  const roleLabel = computed(() => (user.value?.role === 'admin' ? '管理员' : '仓管员'))

  async function login(username: string, password: string) {
    const data = await authApi.login({ username, password })
    token.value = data.token
    user.value = data.user
    localStorage.setItem(TOKEN_KEY, data.token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
    return data
  }

  /** 刷新页面后校验令牌是否仍有效，顺带拿到最新的角色与名称。 */
  async function refresh() {
    if (!token.value) return
    const me = await authApi.me()
    user.value = me
    localStorage.setItem(USER_KEY, JSON.stringify(me))
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  return { token, user, isLogin, isAdmin, displayName, roleLabel, login, refresh, logout }
})
