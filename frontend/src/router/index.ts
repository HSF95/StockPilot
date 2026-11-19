import { createRouter, createWebHistory } from 'vue-router'
import { TOKEN_KEY } from '../api/token'

/**
 * 路由与导航菜单同源：菜单标题、图标直接写在 meta 上，布局组件读 meta 渲染，
 * 避免「加了页面忘记加菜单」这类低级不一致。
 */
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: () => import('../layouts/AppLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('../views/DashboardView.vue'),
        meta: { title: '驾驶舱', icon: 'dashboard', group: '概览' },
      },
      {
        path: 'inventory',
        name: 'inventory',
        component: () => import('../views/InventoryView.vue'),
        meta: { title: '库存查询', icon: 'inventory', group: '库存' },
      },
      {
        path: 'orders/inbound',
        name: 'inbound',
        component: () => import('../views/orders/OrderView.vue'),
        props: { kind: 'inbound' },
        meta: { title: '入库单', icon: 'orders', group: '单据' },
      },
      {
        path: 'orders/outbound',
        name: 'outbound',
        component: () => import('../views/orders/OrderView.vue'),
        props: { kind: 'outbound' },
        meta: { title: '出库单', icon: 'orders', group: '单据' },
      },
      {
        path: 'orders/transfer',
        name: 'transfer',
        component: () => import('../views/orders/OrderView.vue'),
        props: { kind: 'transfer' },
        meta: { title: '移库单', icon: 'orders', group: '单据' },
      },
      {
        path: 'orders/stocktake',
        name: 'stocktake',
        component: () => import('../views/orders/StocktakeView.vue'),
        meta: { title: '盘点单', icon: 'stocktake', group: '单据' },
      },
      {
        path: 'master/materials',
        name: 'materials',
        component: () => import('../views/master/MaterialView.vue'),
        meta: { title: '材料档案', icon: 'master', group: '档案' },
      },
      {
        path: 'master/warehouses',
        name: 'warehouses',
        component: () => import('../views/master/WarehouseView.vue'),
        meta: { title: '仓库档案', icon: 'master', group: '档案' },
      },
      {
        path: 'master/projects',
        name: 'projects',
        component: () => import('../views/master/ProjectView.vue'),
        meta: { title: '项目档案', icon: 'master', group: '档案' },
      },
      {
        path: 'stats',
        name: 'stats',
        component: () => import('../views/StatsView.vue'),
        meta: { title: '统计报表', icon: 'stats', group: '分析' },
      },
      {
        path: 'config/dicts',
        name: 'dicts',
        component: () => import('../views/config/DictView.vue'),
        meta: { title: '数据字典', icon: 'config', group: '配置' },
      },
      {
        path: 'config/code-rules',
        name: 'code-rules',
        component: () => import('../views/config/CodeRuleView.vue'),
        meta: { title: '编码规则', icon: 'config', group: '配置' },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const hasToken = Boolean(localStorage.getItem(TOKEN_KEY))
  if (!to.meta.public && !hasToken) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.path === '/login' && hasToken) {
    return { path: '/dashboard' }
  }
  return true
})

router.afterEach((to) => {
  const title = (to.meta.title as string) || ''
  document.title = title ? `${title} · 材料仓库管理系统` : '材料仓库管理系统'
})

export default router
