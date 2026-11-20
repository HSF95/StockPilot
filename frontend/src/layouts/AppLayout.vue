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
import AgentChat from '../components/AgentChat.vue'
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

/** 仓库助手：标题栏入口，任何页面都能唤起，抽屉里保留会话上下文。 */
const chatOpen = ref(false)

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

      <div class="agent-launch">
        <button class="agent-entry" :class="{ 'is-open': chatOpen }" title="仓库助手：说一句话完成入库、出库、移库与查询" @click="chatOpen = true">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <rect x="4" y="7.5" width="16" height="12" rx="3.5" />
            <path d="M12 3.5v4" />
            <circle cx="9" cy="13" r="1.35" fill="currentColor" stroke="none" />
            <circle cx="15" cy="13" r="1.35" fill="currentColor" stroke="none" />
            <path d="M9.5 16.4h5" />
          </svg>
        </button>
        <span class="agent-hint" @click="chatOpen = true">👈搞不懂？问它就行了</span>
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

    <el-drawer
      v-model="chatOpen"
      class="agent-drawer"
      :with-header="false"
      direction="rtl"
      size="390px"
      append-to-body
    >
      <AgentChat @close="chatOpen = false" />
    </el-drawer>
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

/* 入口紧贴系统标题右侧：图标 + 一句引导，点击区包含文字，命中面积更大 */
.agent-launch {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-right: auto;
}

/* 一条 18px 的竖线，把入口与标题分开，又不像整块分隔条那么重 */
.agent-launch::before {
  content: '';
  width: 1px;
  height: 18px;
  margin-right: 6px;
  background: var(--ct-split);
}

.agent-entry {
  position: relative;
  width: 34px;
  height: 34px;
  flex: none;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 10px;
  /* 与标题栏白底拉开距离：主色到紫的渐变 + 同色投影 */
  background: linear-gradient(135deg, #4a80f8 0%, #7a5cf5 100%);
  color: #fff;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(74, 124, 247, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.28);
  transition: transform 0.16s ease, box-shadow 0.16s ease, filter 0.16s ease;
}

/* 呼吸光环：每 3.6 秒一次，克制但能被余光扫到 */
.agent-entry::after {
  content: '';
  position: absolute;
  inset: -3px;
  border-radius: 13px;
  border: 1.5px solid rgba(94, 116, 246, 0.45);
  animation: agent-pulse 3.6s ease-out infinite;
  pointer-events: none;
}

@keyframes agent-pulse {
  0% {
    transform: scale(0.9);
    opacity: 0.85;
  }
  70% {
    transform: scale(1.28);
    opacity: 0;
  }
  100% {
    transform: scale(1.28);
    opacity: 0;
  }
}

.agent-entry:hover,
.agent-entry.is-open {
  transform: translateY(-1px);
  filter: brightness(1.04);
  box-shadow: 0 5px 16px rgba(86, 110, 246, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.32);
}

.agent-entry:active {
  transform: translateY(0);
}

.agent-hint {
  font-size: 12px;
  line-height: 1.4;
  color: var(--ct-text-3);
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
  transition: color 0.16s ease;
}

.agent-hint:hover {
  color: var(--ct-primary);
}

@media (max-width: 1180px) {
  .agent-hint {
    display: none;
  }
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

<style>
/* 抽屉挂载在 body 下，scoped 样式命中不到，这里用全局类收口手机比例的观感 */
.agent-drawer {
  max-width: 92vw;
  border-left: 0.5px solid var(--ct-split);
}

.agent-drawer .el-drawer__body {
  padding: 0;
  overflow: hidden;
}
</style>
