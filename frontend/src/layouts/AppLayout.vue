<script setup lang="ts">
/**
 * 应用骨架：顶部栏 + 左侧导航 + 内容区。
 *
 * 菜单从路由表推导（标题、图标、分组都写在路由 meta 上），
 * 不在这里再维护一份菜单数组，避免加了页面忘了加菜单。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import NavIcon from '../components/NavIcon'
import { useAuthStore } from '../stores/auth'
import { useMetaStore } from '../stores/meta'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const meta = useMetaStore()

interface MenuItem {
  path: string
  title: string
  icon: string
}
interface MenuGroup {
  name: string
  items: MenuItem[]
}

const groups = computed<MenuGroup[]>(() => {
  const root = router.options.routes.find((item) => item.path === '/')
  const children = (root?.children || []) as Array<{
    path: string
    meta?: { title?: string; icon?: string; group?: string; hidden?: boolean }
  }>
  const map = new Map<string, MenuItem[]>()
  for (const child of children) {
    const m = child.meta
    if (!m?.title || m.hidden) continue
    const group = m.group || '其他'
    if (!map.has(group)) map.set(group, [])
    map.get(group)!.push({ path: `/${child.path}`, title: m.title, icon: m.icon || 'orders' })
  }
  return Array.from(map.entries()).map(([name, items]) => ({ name, items }))
})

const activePath = computed(() => route.path)
const currentTitle = computed(() => (route.meta.title as string) || '')

/** 折叠状态只影响观感，刷新后回到展开，不做持久化。 */
const collapsed = ref(false)

onMounted(() => {
  // 字典与下拉数据全站共用，进来先拉一次；失败不阻塞页面渲染
  meta.load().catch(() => {})
  auth.refresh().catch(() => {})
})

async function handleLogout() {
  try {
    await ElMessageBox.confirm('退出后需要重新登录，确定退出吗？', '退出登录', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  auth.logout()
  meta.reset()
  router.replace('/login')
}

function onCommand(command: string) {
  if (command === 'logout') handleLogout()
}
</script>

<template>
  <div class="app">
    <header class="app-header">
      <div class="brand">
        <div class="brand-mark">W</div>
        <div class="brand-text">
          <span class="brand-name">材料仓库管理系统</span>
          <span class="brand-sub">Material Warehouse</span>
        </div>
      </div>

      <div class="header-right">
        <span class="header-page">{{ currentTitle }}</span>
        <el-dropdown trigger="click" @command="onCommand">
          <span class="user">
            <span class="avatar">{{ auth.displayName.slice(0, 1) }}</span>
            <span class="user-name">{{ auth.displayName }}</span>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item disabled>
                {{ auth.user?.username }} · {{ auth.roleLabel }}
              </el-dropdown-item>
              <el-dropdown-item divided command="logout">
                <NavIcon name="logout" :size="14" style="margin-right: 6px" />退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>

    <div class="app-main">
      <aside class="ct-sider app-sider" :class="{ 'is-collapsed': collapsed }">
        <nav class="menu">
          <template v-for="group in groups" :key="group.name">
            <div v-if="!collapsed" class="ct-menu-group">{{ group.name }}</div>
            <router-link
              v-for="item in group.items"
              :key="item.path"
              :to="item.path"
              class="ct-menu-item"
              :class="{ 'is-active': activePath === item.path, 'is-icon-only': collapsed }"
              :title="collapsed ? item.title : undefined"
            >
              <NavIcon :name="item.icon" :size="17" style="margin-right: 10px" />
              <span v-if="!collapsed">{{ item.title }}</span>
            </router-link>
          </template>
        </nav>

        <div class="sider-foot" @click="collapsed = !collapsed">
          <span class="collapse-arrow" :class="{ 'is-collapsed': collapsed }">‹</span>
          <span v-if="!collapsed">收起导航</span>
        </div>
      </aside>

      <main class="app-content">
        <router-view v-slot="{ Component, route: current }">
          <keep-alive :max="8">
            <component :is="Component" :key="current.path" />
          </keep-alive>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--ct-bg-page);
}

.app-header {
  height: var(--ct-header-h);
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px 0 18px;
  background: #fff;
  border-bottom: 0.5px solid var(--ct-split);
  z-index: 10;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  width: calc(var(--ct-sider-w) - 18px);
}

.brand-mark {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: linear-gradient(135deg, #2975f9, #1756d4);
  color: #fff;
  font-size: 15px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  letter-spacing: 0;
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.brand-name {
  font-size: 15px;
  font-weight: 500;
  color: var(--ct-text-1);
  letter-spacing: 0.2px;
}

.brand-sub {
  font-size: 10px;
  color: var(--ct-text-4);
  letter-spacing: 0.6px;
  text-transform: uppercase;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.header-page {
  font-size: 13px;
  color: var(--ct-text-3);
}

.user {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  outline: none;
}

.avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--ct-primary-light);
  color: var(--ct-primary);
  font-size: 13px;
  font-weight: 500;
  display: flex;
  align-items: center;
  justify-content: center;
}

.user-name {
  font-size: 13px;
  color: var(--ct-text-1);
}

.user-role {
  font-size: 11px;
  color: var(--ct-text-3);
  border: 0.5px solid var(--ct-split);
  border-radius: 3px;
  padding: 0 4px;
  line-height: 16px;
}

.app-main {
  flex: 1;
  display: flex;
  min-height: 0;
}

.app-sider {
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  overflow-x: hidden;
  transition: width 0.18s ease;
}

.app-sider.is-collapsed {
  width: 60px;
}

.menu {
  flex: 1;
  padding-bottom: 8px;
}

.is-icon-only {
  padding: 0;
  justify-content: center;
}

.is-icon-only.is-active {
  padding-left: 0;
}

.sider-foot {
  height: 40px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 20px;
  font-size: 12px;
  color: var(--ct-text-4);
  border-top: 0.5px solid var(--ct-split);
  cursor: pointer;
  user-select: none;
}

.sider-foot:hover {
  color: var(--ct-text-2);
}

.collapse-arrow {
  display: inline-block;
  transform: rotate(0deg);
  transition: transform 0.18s ease;
  font-size: 14px;
  line-height: 1;
}

.collapse-arrow.is-collapsed {
  transform: rotate(180deg);
}

.app-content {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 16px;
}
</style>
