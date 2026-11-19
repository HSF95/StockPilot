<script setup lang="ts">
/**
 * 库存查询：明细、预警、流水三个视图。
 *
 * 数量跨计量单位不可相加（吨、块、米混在一起没有意义），
 * 因此合计只报「行数 + 金额」，不报总数量。
 */
import { computed, onActivated, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { inventoryApi, materialApi, type MaterialOption } from '../api'
import { useMetaStore } from '../stores/meta'
import { dt, ledgerBiz, money, qty } from '../utils/format'

const route = useRoute()
const router = useRouter()
const meta = useMetaStore()

const activeTab = ref<string>((route.query.tab as string) || 'detail')

// ---------------------------------------------------------------- 明细

const detailLoading = ref(false)
const detailRows = ref<any[]>([])
const detailTotal = ref(0)
const detailPage = ref(1)
const detailPageSize = ref(20)
const detailSummary = reactive({ row_count: 0, total_amount: 0 })
const detailFilter = reactive({
  keyword: '',
  warehouse_id: null as number | null,
  category_code: '' as string,
  only_low: false,
  include_zero: false,
})

function detailParams() {
  return {
    keyword: detailFilter.keyword || undefined,
    warehouse_id: detailFilter.warehouse_id || undefined,
    category_code: detailFilter.category_code || undefined,
    only_low: detailFilter.only_low || undefined,
    include_zero: detailFilter.include_zero || undefined,
    page: detailPage.value,
    page_size: detailPageSize.value,
  }
}

async function loadDetail() {
  detailLoading.value = true
  try {
    const [page, summary] = await Promise.all([
      inventoryApi.list(detailParams()),
      inventoryApi.summary({
        keyword: detailFilter.keyword || undefined,
        warehouse_id: detailFilter.warehouse_id || undefined,
        category_code: detailFilter.category_code || undefined,
        only_low: detailFilter.only_low || undefined,
      }),
    ])
    detailRows.value = page.items
    detailTotal.value = page.total
    detailSummary.row_count = summary.row_count
    detailSummary.total_amount = summary.total_amount
  } finally {
    detailLoading.value = false
  }
}

function searchDetail() {
  detailPage.value = 1
  loadDetail()
}

function resetDetail() {
  Object.assign(detailFilter, {
    keyword: '',
    warehouse_id: null,
    category_code: '',
    only_low: false,
    include_zero: false,
  })
  searchDetail()
}

// ---------------------------------------------------------------- 预警

const alertLoading = ref(false)
const alertRows = ref<any[]>([])

async function loadAlerts() {
  alertLoading.value = true
  try {
    alertRows.value = await inventoryApi.alerts({ limit: 200 })
  } finally {
    alertLoading.value = false
  }
}

// ---------------------------------------------------------------- 流水

const ledgerLoading = ref(false)
const ledgerRows = ref<any[]>([])
const ledgerTotal = ref(0)
const ledgerPage = ref(1)
const ledgerPageSize = ref(20)
const materialOptions = ref<MaterialOption[]>([])
const ledgerFilter = reactive({
  material_id: null as number | null,
  warehouse_id: null as number | null,
  biz_type: '' as string,
  biz_no: '',
  range: null as [string, string] | null,
})

async function loadLedger() {
  ledgerLoading.value = true
  try {
    const page = await inventoryApi.ledger({
      material_id: ledgerFilter.material_id || undefined,
      warehouse_id: ledgerFilter.warehouse_id || undefined,
      biz_type: ledgerFilter.biz_type || undefined,
      biz_no: ledgerFilter.biz_no || undefined,
      start: ledgerFilter.range?.[0],
      end: ledgerFilter.range?.[1],
      page: ledgerPage.value,
      page_size: ledgerPageSize.value,
    })
    ledgerRows.value = page.items
    ledgerTotal.value = page.total
  } finally {
    ledgerLoading.value = false
  }
}

function searchLedger() {
  ledgerPage.value = 1
  loadLedger()
}

function resetLedger() {
  Object.assign(ledgerFilter, { material_id: null, warehouse_id: null, biz_type: '', biz_no: '', range: null })
  searchLedger()
}

/** 从流水跳到对应单据列表，按单号筛。 */
function openOrder(row: any) {
  const map: Record<string, string> = {
    IN: '/orders/inbound',
    OUT: '/orders/outbound',
    TRANSFER_IN: '/orders/transfer',
    TRANSFER_OUT: '/orders/transfer',
    ADJUST: '/orders/stocktake',
  }
  router.push({ path: map[row.biz_type] || '/inventory', query: { keyword: row.biz_no } })
}

const bizOptions = [
  { value: 'IN', label: '入库' },
  { value: 'OUT', label: '出库' },
  { value: 'TRANSFER_OUT', label: '移出' },
  { value: 'TRANSFER_IN', label: '移入' },
  { value: 'ADJUST', label: '盘点调整' },
]

// ---------------------------------------------------------------- 联动

function switchTab(tab: string) {
  activeTab.value = tab
}

watch(activeTab, (tab) => {
  router.replace({ query: { ...route.query, tab } })
  if (tab === 'alert' && alertRows.value.length === 0) loadAlerts()
  if (tab === 'ledger' && ledgerRows.value.length === 0) loadLedger()
})

watch(
  () => route.query.tab,
  (tab) => {
    if (tab && tab !== activeTab.value) activeTab.value = tab as string
  },
)

const alertCount = computed(() => alertRows.value.length)

async function init() {
  await meta.load()
  loadDetail()
  if (activeTab.value === 'alert') loadAlerts()
  if (activeTab.value === 'ledger') loadLedger()
  if (materialOptions.value.length === 0) {
    materialOptions.value = await materialApi.options({ limit: 500 })
  }
}

onMounted(init)
onActivated(() => {
  // 从单据页返回时库存可能已变化，刷新当前视图
  if (activeTab.value === 'detail') loadDetail()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">库存查询</h2>
        <p class="page-sub">
          库存以「材料 × 仓库」为一行；低于安全库存按材料合计判定，同一材料只出现一次
        </p>
      </div>
      <div class="page-actions">
        <el-button
          type="primary"
          @click="activeTab === 'detail' ? loadDetail() : activeTab === 'alert' ? loadAlerts() : loadLedger()"
        >
          刷新
        </el-button>
      </div>
    </div>

    <div class="ct-card tab-card">
      <el-tabs :model-value="activeTab" @tab-change="switchTab">
        <el-tab-pane label="库存明细" name="detail" />
        <el-tab-pane name="alert">
          <template #label>
            低于安全库存
            <span v-if="alertCount" class="tab-badge">{{ alertCount }}</span>
          </template>
        </el-tab-pane>
        <el-tab-pane label="库存流水" name="ledger" />
      </el-tabs>

      <!-- 明细 -->
      <div v-show="activeTab === 'detail'" class="tab-body">
        <div class="filter-bar">
          <el-input
            v-model="detailFilter.keyword"
            placeholder="材料编码 / 名称 / 规格"
            clearable
            @keyup.enter="searchDetail"
            @clear="searchDetail"
          />
          <el-select v-model="detailFilter.warehouse_id" placeholder="全部仓库" clearable @change="searchDetail">
            <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
          </el-select>
          <el-select v-model="detailFilter.category_code" placeholder="全部类别" clearable @change="searchDetail">
            <el-option v-for="c in meta.options('material_category')" :key="c.value" :label="c.label" :value="c.value" />
          </el-select>
          <el-checkbox v-model="detailFilter.only_low" @change="searchDetail">只看偏低</el-checkbox>
          <el-checkbox v-model="detailFilter.include_zero" @change="searchDetail">显示零库存</el-checkbox>
          <span class="filter-grow" />
          <el-button @click="resetDetail">重置</el-button>
          <el-button type="primary" @click="searchDetail">查询</el-button>
        </div>

        <div class="table-card" v-loading="detailLoading">
          <el-table :data="detailRows" size="small" :show-overflow-tooltip="true">
            <el-table-column prop="material_code" label="材料编码" width="110" />
            <el-table-column prop="material_name" label="材料名称" min-width="140" />
            <el-table-column prop="spec" label="规格" min-width="150" show-overflow-tooltip />
            <el-table-column prop="warehouse_name" label="仓库" width="130" />
            <el-table-column label="数量" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong">{{ qty(row.qty) }}</span>
                <span class="unit">{{ row.unit }}</span>
              </template>
            </el-table-column>
            <el-table-column label="金额" width="130" align="right">
              <template #default="{ row }">
                <span class="ct-num">{{ money(row.amount) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="安全库存" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num text-muted">{{ row.safety_stock ? qty(row.safety_stock) : '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="80">
              <template #default="{ row }">
                <span class="ct-tag" :class="row.is_low ? 'ct-tag--danger' : 'ct-tag--muted'">
                  {{ row.is_low ? '偏低' : '正常' }}
                </span>
              </template>
            </el-table-column>
            <template #empty>当前条件下没有库存记录</template>
          </el-table>

          <div class="pager">
            <span class="pager-total">
              共 <b>{{ detailTotal }}</b> 行 · 筛选合计金额
              <b>{{ money(detailSummary.total_amount) }}</b> 元
            </span>
            <el-pagination
              v-model:current-page="detailPage"
              v-model:page-size="detailPageSize"
              :total="detailTotal"
              :page-sizes="[20, 50, 100]"
              layout="sizes, prev, pager, next"
              background
              small
              @current-change="loadDetail"
              @size-change="searchDetail"
            />
          </div>
        </div>
      </div>

      <!-- 预警 -->
      <div v-show="activeTab === 'alert'" class="tab-body">
        <div class="alert-note">
          安全库存挂在材料档案上，判定用该材料的全系统合计库存。缺口 = 安全库存 − 合计库存，按缺口降序。
        </div>
        <div class="table-card" v-loading="alertLoading">
          <el-table :data="alertRows" size="small" :show-overflow-tooltip="true">
            <el-table-column prop="material_code" label="材料编码" width="110" />
            <el-table-column prop="material_name" label="材料名称" min-width="150" />
            <el-table-column prop="spec" label="规格" min-width="160" />
            <el-table-column label="合计库存" width="120" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong">{{ qty(row.qty) }}</span>
                <span class="unit">{{ row.unit }}</span>
              </template>
            </el-table-column>
            <el-table-column label="安全库存" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num">{{ qty(row.safety_stock) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="缺口" width="120" align="right">
              <template #default="{ row }">
                <span class="ct-num text-danger num-strong">{{ qty(row.gap) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="补货建议" min-width="180">
              <template #default="{ row }">
                <span class="text-muted">
                  建议补 {{ qty(Math.ceil(row.gap * 100) / 100) }} {{ row.unit }}，可覆盖至安全库存线
                </span>
              </template>
            </el-table-column>
            <template #empty>所有材料均高于安全库存</template>
          </el-table>
        </div>
      </div>

      <!-- 流水 -->
      <div v-show="activeTab === 'ledger'" class="tab-body">
        <div class="filter-bar">
          <el-select
            v-model="ledgerFilter.material_id"
            placeholder="全部材料"
            filterable
            clearable
            style="width: 220px"
            @change="searchLedger"
          >
            <el-option
              v-for="m in materialOptions"
              :key="m.value"
              :label="`${m.code} ${m.name} ${m.spec}`"
              :value="m.value as number"
            />
          </el-select>
          <el-select v-model="ledgerFilter.warehouse_id" placeholder="全部仓库" clearable @change="searchLedger">
            <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
          </el-select>
          <el-select v-model="ledgerFilter.biz_type" placeholder="全部业务" clearable @change="searchLedger">
            <el-option v-for="b in bizOptions" :key="b.value" :label="b.label" :value="b.value" />
          </el-select>
          <el-input v-model="ledgerFilter.biz_no" placeholder="单号" clearable style="width: 160px" @keyup.enter="searchLedger" />
          <el-date-picker
            v-model="ledgerFilter.range"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            @change="searchLedger"
          />
          <span class="filter-grow" />
          <el-button @click="resetLedger">重置</el-button>
          <el-button type="primary" @click="searchLedger">查询</el-button>
        </div>

        <div class="table-card" v-loading="ledgerLoading">
          <el-table :data="ledgerRows" size="small" :show-overflow-tooltip="true" @row-dblclick="openOrder">
            <el-table-column label="时间" width="140">
              <template #default="{ row }">
                <span class="ct-num">{{ dt(row.created_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="material_name" label="材料" min-width="150" />
            <el-table-column prop="spec" label="规格" min-width="140" />
            <el-table-column prop="warehouse_name" label="仓库" width="120" />
            <el-table-column label="业务" width="96">
              <template #default="{ row }">
                <span class="ct-tag" :class="`ct-tag--${ledgerBiz(row.biz_type).tone}`">
                  {{ ledgerBiz(row.biz_type).label }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="biz_no" label="单号" width="160" />
            <el-table-column label="变动" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong" :class="row.qty_change >= 0 ? 'num-in' : 'num-out'">
                  {{ row.qty_change >= 0 ? '+' : '' }}{{ qty(row.qty_change) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="结存" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num">{{ qty(row.qty_after) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="operator" label="操作人" width="90" />
            <el-table-column prop="remark" label="备注" min-width="140" />
            <template #empty>暂无流水，双击行可跳到对应单据</template>
          </el-table>

          <div class="pager">
            <span class="pager-total">共 <b>{{ ledgerTotal }}</b> 条变动记录 · 双击行可跳转到来源单据</span>
            <el-pagination
              v-model:current-page="ledgerPage"
              v-model:page-size="ledgerPageSize"
              :total="ledgerTotal"
              :page-sizes="[20, 50, 100]"
              layout="sizes, prev, pager, next"
              background
              small
              @current-change="loadLedger"
              @size-change="searchLedger"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tab-card {
  padding: 0 16px 16px;
}

.tab-card :deep(.el-tabs__header) {
  margin-bottom: 12px;
}

.tab-card :deep(.el-tabs__nav-wrap::after) {
  height: 0.5px;
  background: var(--ct-split);
}

.tab-body {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.tab-badge {
  display: inline-block;
  min-width: 18px;
  height: 18px;
  line-height: 18px;
  padding: 0 5px;
  margin-left: 6px;
  border-radius: 9px;
  background: var(--ct-danger-bg);
  color: var(--ct-danger);
  font-size: 11px;
  text-align: center;
}

.alert-note {
  padding: 8px 12px;
  margin-bottom: 10px;
  border-radius: var(--ct-radius-sm);
  background: var(--ct-warning-bg);
  color: #8a5b00;
  font-size: 12px;
  line-height: 1.7;
}

.unit {
  margin-left: 3px;
  font-size: 11px;
  color: var(--ct-text-4);
}

.tab-body .filter-bar {
  padding: 0 0 10px;
}

.tab-body .table-card {
  border: 0.5px solid var(--ct-split);
}
</style>
