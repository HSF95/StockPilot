<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import EChart from '../components/EChart.vue'
import { dashboardApi } from '../api'
import { useMetaStore } from '../stores/meta'
import { compactMoney, dt, money, orderStatus } from '../utils/format'

const router = useRouter()
const meta = useMetaStore()

const data = ref<any>(null)
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    data.value = await dashboardApi.overview()
  } finally {
    loading.value = false
  }
}

onMounted(load)

const metrics = computed(() => data.value?.metrics || {})

/** 指标条只放"看一眼就知道今天怎么样"的数，总量类放在右侧卡片。 */
const cards = computed(() => [
  {
    key: 'total',
    label: '库存总金额',
    value: compactMoney(metrics.value.total_amount),
    sub: `${metrics.value.material_count ?? 0} 种材料 · ${metrics.value.warehouse_count ?? 0} 个仓库`,
    tone: 'primary',
  },
  {
    key: 'in',
    label: '今日入库金额',
    value: compactMoney(metrics.value.today_in_amount),
    sub: `${metrics.value.today_orders?.inbound ?? 0} 张入库单`,
    tone: 'success',
  },
  {
    key: 'out',
    label: '今日出库金额',
    value: compactMoney(metrics.value.today_out_amount),
    sub: `${metrics.value.today_orders?.outbound ?? 0} 张出库单`,
    tone: 'warning',
  },
  {
    key: 'low',
    label: '低于安全库存',
    value: String(metrics.value.low_stock_count ?? 0),
    sub: '按材料合计判定',
    tone: 'danger',
    to: '/inventory?tab=alert',
  },
  {
    key: 'pending',
    label: '待处理单据',
    value: String(metrics.value.pending_total ?? 0),
    sub: '草稿状态未确认',
    tone: 'info',
    to: '/orders/inbound?status=draft',
  },
])

const trendOption = computed(() => {
  const rows = data.value?.trend || []
  return {
    grid: { left: 44, right: 16, top: 28, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v: number) => `${money(v)} 元`,
    },
    legend: {
      right: 4,
      top: 0,
      icon: 'roundRect',
      itemWidth: 8,
      itemHeight: 8,
      textStyle: { color: '#8c8c8c', fontSize: 12 },
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: rows.map((r: any) => r.date.slice(5)),
      axisLine: { lineStyle: { color: 'rgba(0,0,0,0.1)' } },
      axisTick: { show: false },
      axisLabel: { color: '#8c8c8c', fontSize: 12 },
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: 'rgba(0,0,0,0.05)' } },
      axisLabel: {
        color: '#8c8c8c',
        fontSize: 11,
        formatter: (v: number) => (v >= 10000 ? `${v / 10000}万` : String(v)),
      },
    },
    series: [
      {
        name: '入库金额',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 5,
        data: rows.map((r: any) => r.in_amount),
        itemStyle: { color: '#2975f9' },
        lineStyle: { width: 2 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(41,117,249,0.18)' },
              { offset: 1, color: 'rgba(41,117,249,0.01)' },
            ],
          },
        },
      },
      {
        name: '出库金额',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 5,
        data: rows.map((r: any) => r.out_amount),
        itemStyle: { color: '#ed9600' },
        lineStyle: { width: 2 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(237,150,0,0.16)' },
              { offset: 1, color: 'rgba(237,150,0,0.01)' },
            ],
          },
        },
      },
    ],
  }
})

const warehouseOption = computed(() => {
  const rows = data.value?.warehouse_dist || []
  return {
    tooltip: {
      trigger: 'item',
      formatter: (p: any) => `${p.name}<br/>${money(p.value)} 元（${p.percent}%）`,
    },
    legend: {
      bottom: 0,
      left: 'center',
      icon: 'circle',
      itemWidth: 8,
      itemHeight: 8,
      textStyle: { color: '#595959', fontSize: 12 },
    },
    color: ['#2975f9', '#5491fa', '#94bbfb', '#00ac03', '#ed9600'],
    series: [
      {
        type: 'pie',
        radius: ['52%', '72%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        itemStyle: { borderColor: '#fff', borderWidth: 2 },
        label: { show: false },
        emphasis: { label: { show: false } },
        data: rows.map((r: any) => ({ name: r.name, value: r.amount })),
      },
    ],
  }
})

const categoryOption = computed(() => {
  const rows = [...(data.value?.category_dist || [])].sort((a: any, b: any) => a.amount - b.amount)
  return {
    grid: { left: 68, right: 46, top: 8, bottom: 8 },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: number) => `${money(v)} 元` },
    xAxis: { type: 'value', axisLabel: { show: false }, splitLine: { show: false } },
    yAxis: {
      type: 'category',
      data: rows.map((r: any) => meta.label('material_category', r.category_code)),
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#595959', fontSize: 12 },
    },
    series: [
      {
        type: 'bar',
        barWidth: 12,
        itemStyle: { color: '#2975f9', borderRadius: [0, 6, 6, 0] },
        label: {
          show: true,
          position: 'right',
          formatter: (p: any) => compactMoney(p.value),
          color: '#8c8c8c',
          fontSize: 11,
        },
        data: rows.map((r: any) => r.amount),
      },
    ],
  }
})

const pendingItems = computed(() => {
  const p = metrics.value.pending || {}
  return [
    { label: '入库待确认', value: p.inbound || 0, to: '/orders/inbound?status=draft' },
    { label: '出库待确认', value: p.outbound || 0, to: '/orders/outbound?status=draft' },
    { label: '移库待确认', value: p.transfer || 0, to: '/orders/transfer?status=draft' },
    { label: '盘点待确认', value: p.stocktake || 0, to: '/orders/stocktake?status=draft' },
  ]
})

const ORDER_PATH: Record<string, string> = {
  inbound: '/orders/inbound',
  outbound: '/orders/outbound',
  transfer: '/orders/transfer',
  stocktake: '/orders/stocktake',
}

function openOrder(row: any) {
  router.push({ path: ORDER_PATH[row.type] || '/dashboard', query: { keyword: row.order_no } })
}
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">驾驶舱</h2>
        <p class="page-sub">
          库存与单据的当日概览，金额口径，不含草稿单
          <span v-if="data?.generated_at"> · 数据截至 {{ dt(data.generated_at) }}</span>
        </p>
      </div>
      <el-button text @click="load">刷新</el-button>
    </div>

    <div class="metric-row">
      <div
        v-for="card in cards"
        :key="card.key"
        class="metric ct-card"
        :class="[`metric--${card.tone}`, { 'is-link': card.to }]"
        @click="card.to && router.push(card.to)"
      >
        <div class="metric-label">{{ card.label }}</div>
        <div class="metric-value ct-num">{{ card.value }}</div>
        <div class="metric-sub">{{ card.sub }}</div>
      </div>
    </div>

    <div class="grid">
      <section class="ct-card span-8">
        <div class="card-head">
          <span class="ct-card-title">近 7 日出入库金额</span>
          <span class="card-note">单位：元</span>
        </div>
        <div class="card-body">
          <EChart :option="trendOption" height="236px" />
        </div>
      </section>

      <section class="ct-card span-4">
        <div class="card-head">
          <span class="ct-card-title">仓库库存分布</span>
          <span class="card-note">按金额</span>
        </div>
        <div class="card-body">
          <EChart :option="warehouseOption" height="236px" />
        </div>
      </section>

      <section class="ct-card span-8">
        <div class="card-head">
          <span class="ct-card-title">最近单据</span>
          <span class="card-note">四类单据混排，点击按单号查询</span>
        </div>
        <div class="card-body card-body--flush">
          <el-table
            :data="data?.recent_orders || []"
            size="small"
            :show-overflow-tooltip="true"
            @row-click="openOrder"
          >
            <el-table-column prop="type_label" label="类型" width="72" />
            <el-table-column prop="order_no" label="单号" min-width="150" />
            <el-table-column prop="warehouse_name" label="仓库" min-width="120" />
            <el-table-column label="状态" width="88">
              <template #default="{ row }">
                <span class="ct-tag" :class="`ct-tag--${orderStatus(row.status).tone}`">
                  {{ orderStatus(row.status).label }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="created_by" label="制单人" width="90" />
            <el-table-column label="制单时间" width="140">
              <template #default="{ row }">
                <span class="ct-num">{{ dt(row.created_at) }}</span>
              </template>
            </el-table-column>
            <template #empty>暂无单据</template>
          </el-table>
        </div>
      </section>

      <div class="span-4 side-col">
        <section class="ct-card">
          <div class="card-head">
            <span class="ct-card-title">待办</span>
            <span class="card-note">草稿单据未影响库存</span>
          </div>
          <div class="pending-list">
            <div
              v-for="item in pendingItems"
              :key="item.label"
              class="pending-item"
              @click="router.push(item.to)"
            >
              <span class="pending-label">{{ item.label }}</span>
              <span class="pending-value ct-num" :class="{ 'is-zero': item.value === 0 }">
                {{ item.value }}
              </span>
            </div>
          </div>
        </section>

        <section class="ct-card">
          <div class="card-head">
            <span class="ct-card-title">库存类别分布</span>
          </div>
          <div class="card-body">
            <EChart :option="categoryOption" height="150px" />
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.metric-row {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.metric {
  padding: 14px 16px;
  cursor: default;
  position: relative;
  overflow: hidden;
}

.metric.is-link {
  cursor: pointer;
}

.metric.is-link:hover {
  border-color: rgba(41, 117, 249, 0.35);
}

.metric::after {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--ct-text-4);
}

.metric--primary::after {
  background: var(--ct-primary);
}
.metric--success::after {
  background: var(--ct-success);
}
.metric--warning::after {
  background: var(--ct-warning);
}
.metric--danger::after {
  background: var(--ct-danger);
}
.metric--info::after {
  background: #94bbfb;
}

.metric-label {
  font-size: 12px;
  color: var(--ct-text-3);
}

.metric-value {
  margin: 6px 0 4px;
  font-size: 24px;
  font-weight: 500;
  color: var(--ct-text-1);
  line-height: 1.2;
}

.metric-sub {
  font-size: 12px;
  color: var(--ct-text-4);
}

.grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 12px;
}

.span-8 {
  grid-column: span 8;
}

.span-4 {
  grid-column: span 4;
}

.side-col {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-head {
  height: 44px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 0.5px solid var(--ct-split);
}

.card-note {
  font-size: 12px;
  color: var(--ct-text-4);
}

.card-body {
  padding: 12px 12px 8px;
}

.card-body--flush {
  padding: 0;
}

.card-body--flush :deep(.el-table th.el-table__cell) {
  background: #fafbfc;
}

.card-body--flush :deep(.el-table__row) {
  cursor: pointer;
}

.pending-list {
  padding: 4px 0;
}

.pending-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 40px;
  padding: 0 16px;
  cursor: pointer;
}

.pending-item:hover {
  background: rgba(0, 0, 0, 0.02);
}

.pending-label {
  font-size: 13px;
  color: var(--ct-text-2);
}

.pending-value {
  font-size: 16px;
  font-weight: 500;
  color: var(--ct-warning);
}

.pending-value.is-zero {
  color: var(--ct-text-4);
}

@media (max-width: 1280px) {
  .metric-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .span-8,
  .span-4 {
    grid-column: span 12;
  }
}
</style>
