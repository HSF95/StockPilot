<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { statsApi } from '../api'
import { useMetaStore } from '../stores/meta'
import { money, qty, toDateStr } from '../utils/format'

const meta = useMetaStore()
const activeTab = ref('receipt')

function monthRange(): [string, string] {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth(), 1)
  return [toDateStr(start), toDateStr(now)]
}

// ---------------------------------------------------------------- 收发存

const receiptLoading = ref(false)
const receiptRows = ref<any[]>([])
const receiptFilter = reactive({
  range: monthRange() as [string, string] | null,
  warehouse_id: null as number | null,
  category_code: '',
})

async function loadReceipt() {
  receiptLoading.value = true
  try {
    receiptRows.value = await statsApi.receiptIssue({
      start: receiptFilter.range?.[0],
      end: receiptFilter.range?.[1],
      warehouse_id: receiptFilter.warehouse_id || undefined,
      category_code: receiptFilter.category_code || undefined,
    })
  } finally {
    receiptLoading.value = false
  }
}

// ---------------------------------------------------------------- 消耗排行

const consumptionLoading = ref(false)
const consumptionRows = ref<any[]>([])
const consumptionFilter = reactive({
  range: monthRange() as [string, string] | null,
  project_id: null as number | null,
  warehouse_id: null as number | null,
  limit: 20,
})

async function loadConsumption() {
  consumptionLoading.value = true
  try {
    consumptionRows.value = await statsApi.consumption({
      start: consumptionFilter.range?.[0],
      end: consumptionFilter.range?.[1],
      project_id: consumptionFilter.project_id || undefined,
      warehouse_id: consumptionFilter.warehouse_id || undefined,
      limit: consumptionFilter.limit,
    })
  } finally {
    consumptionLoading.value = false
  }
}

// ---------------------------------------------------------------- 项目用料

const projectLoading = ref(false)
const projectRows = ref<any[]>([])

async function loadProject() {
  projectLoading.value = true
  try {
    projectRows.value = await statsApi.projectUsage()
  } finally {
    projectLoading.value = false
  }
}

function switchTab(tab: string) {
  activeTab.value = tab
  if (tab === 'receipt' && receiptRows.value.length === 0) loadReceipt()
  if (tab === 'consumption' && consumptionRows.value.length === 0) loadConsumption()
  if (tab === 'project' && projectRows.value.length === 0) loadProject()
}

/** 期末 = 期初 + 入 − 出 + 移入 − 移出 + 调整，用于核对后端口径。 */
function closingOf(row: any) {
  return (
    Number(row.opening) +
    Number(row.in_qty) -
    Number(row.out_qty) +
    Number(row.transfer_in) -
    Number(row.transfer_out) +
    Number(row.adjust_qty)
  )
}

onMounted(async () => {
  await meta.load()
  loadReceipt()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">统计报表</h2>
        <p class="page-sub">
          报表按流水时间归期，不按单据录入时间；期初由期前流水累计推导，不依赖上期报表
        </p>
      </div>
    </div>

    <div class="ct-card tab-card">
      <el-tabs :model-value="activeTab" @tab-change="switchTab">
        <el-tab-pane label="收发存汇总" name="receipt" />
        <el-tab-pane label="材料消耗排行" name="consumption" />
        <el-tab-pane label="项目用料" name="project" />
      </el-tabs>

      <!-- 收发存 -->
      <div v-show="activeTab === 'receipt'">
        <div class="filter-bar inner">
          <el-date-picker
            v-model="receiptFilter.range"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            @change="loadReceipt"
          />
          <el-select v-model="receiptFilter.warehouse_id" placeholder="全部仓库" clearable @change="loadReceipt">
            <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
          </el-select>
          <el-select v-model="receiptFilter.category_code" placeholder="全部类别" clearable @change="loadReceipt">
            <el-option v-for="c in meta.options('material_category')" :key="c.value" :label="c.label" :value="c.value" />
          </el-select>
          <span class="filter-grow" />
          <span class="formula">期初 + 入库 − 出库 + 移入 − 移出 ± 调整 = 期末</span>
          <el-button @click="loadReceipt">刷新</el-button>
        </div>

        <div class="table-card" v-loading="receiptLoading">
          <el-table :data="receiptRows" size="small" :show-overflow-tooltip="true">
            <el-table-column prop="material_code" label="编码" width="110" />
            <el-table-column prop="material_name" label="材料" min-width="130" />
            <el-table-column prop="spec" label="规格" min-width="140" />
            <el-table-column label="单位" width="70">
              <template #default="{ row }"><span class="text-muted">{{ meta.label('unit', row.unit) }}</span></template>
            </el-table-column>
            <el-table-column label="期初" width="100" align="right">
              <template #default="{ row }"><span class="ct-num">{{ qty(row.opening) }}</span></template>
            </el-table-column>
            <el-table-column label="入库" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num" :class="row.in_qty ? 'num-in' : 'text-muted'">
                  {{ row.in_qty ? `+${qty(row.in_qty)}` : '0' }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="出库" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num" :class="row.out_qty ? 'num-out' : 'text-muted'">
                  {{ row.out_qty ? `-${qty(row.out_qty)}` : '0' }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="移出" width="96" align="right">
              <template #default="{ row }"><span class="ct-num text-muted">{{ qty(row.transfer_out) }}</span></template>
            </el-table-column>
            <el-table-column label="移入" width="96" align="right">
              <template #default="{ row }"><span class="ct-num text-muted">{{ qty(row.transfer_in) }}</span></template>
            </el-table-column>
            <el-table-column label="调整" width="96" align="right">
              <template #default="{ row }">
                <span class="ct-num" :class="row.adjust_qty > 0 ? 'num-in' : row.adjust_qty < 0 ? 'num-out' : 'text-muted'">
                  {{ row.adjust_qty > 0 ? '+' : '' }}{{ qty(row.adjust_qty) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="期末" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong" :class="{ 'text-danger': Math.abs(closingOf(row) - Number(row.closing)) > 0.001 }">
                  {{ qty(row.closing) }}
                </span>
              </template>
            </el-table-column>
            <template #empty>该期间没有流水记录</template>
          </el-table>
        </div>
      </div>

      <!-- 消耗排行 -->
      <div v-show="activeTab === 'consumption'">
        <div class="filter-bar inner">
          <el-date-picker
            v-model="consumptionFilter.range"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            @change="loadConsumption"
          />
          <el-select v-model="consumptionFilter.project_id" placeholder="全部项目" clearable @change="loadConsumption">
            <el-option v-for="p in meta.projects" :key="p.value" :label="p.label" :value="p.value as number" />
          </el-select>
          <el-select v-model="consumptionFilter.warehouse_id" placeholder="全部仓库" clearable @change="loadConsumption">
            <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
          </el-select>
          <el-select v-model="consumptionFilter.limit" style="width: 120px" @change="loadConsumption">
            <el-option label="前 10 名" :value="10" />
            <el-option label="前 20 名" :value="20" />
            <el-option label="前 50 名" :value="50" />
          </el-select>
          <span class="filter-grow" />
          <el-button @click="loadConsumption">刷新</el-button>
        </div>

        <div class="table-card" v-loading="consumptionLoading">
          <el-table :data="consumptionRows" size="small">
            <el-table-column type="index" label="#" width="56" />
            <el-table-column prop="material_code" label="编码" width="110" />
            <el-table-column prop="material_name" label="材料" min-width="150" />
            <el-table-column prop="spec" label="规格" min-width="150" />
            <el-table-column label="单位" width="80">
              <template #default="{ row }"><span class="text-muted">{{ meta.label('unit', row.unit) }}</span></template>
            </el-table-column>
            <el-table-column label="出库数量" width="130" align="right">
              <template #default="{ row }"><span class="ct-num">{{ qty(row.qty) }}</span></template>
            </el-table-column>
            <el-table-column label="出库金额" width="150" align="right">
              <template #default="{ row }"><span class="ct-num num-strong">{{ money(row.amount) }}</span></template>
            </el-table-column>
            <template #empty>该期间没有出库记录</template>
          </el-table>
        </div>
      </div>

      <!-- 项目用料 -->
      <div v-show="activeTab === 'project'">
        <div class="filter-bar inner">
          <span class="formula">按已确认出库单归集，金额取单据行金额，不按当前参考价重算</span>
          <span class="filter-grow" />
          <el-button @click="loadProject">刷新</el-button>
        </div>

        <div class="table-card" v-loading="projectLoading">
          <el-table :data="projectRows" size="small">
            <el-table-column prop="project_code" label="项目编码" width="130" />
            <el-table-column prop="project_name" label="项目名称" min-width="200" />
            <el-table-column label="材料品种" width="100" align="right">
              <template #default="{ row }"><span class="ct-num">{{ row.material_kinds }}</span></template>
            </el-table-column>
            <el-table-column label="用料数量" width="130" align="right">
              <template #default="{ row }"><span class="ct-num">{{ qty(row.used_qty) }}</span></template>
            </el-table-column>
            <el-table-column label="用料金额" width="150" align="right">
              <template #default="{ row }"><span class="ct-num num-strong">{{ money(row.used_amount) }}</span></template>
            </el-table-column>
            <el-table-column label="计划数量" width="130" align="right">
              <template #default="{ row }"><span class="ct-num text-muted">{{ qty(row.plan_qty) }}</span></template>
            </el-table-column>
            <el-table-column label="计划执行" min-width="180">
              <template #default="{ row }">
                <el-progress
                  :percentage="Math.min(Number(row.progress || 0), 100)"
                  :stroke-width="6"
                  :color="Number(row.progress || 0) >= 100 ? '#e21d1d' : '#2975f9'"
                  :format="() => `${Number(row.progress || 0).toFixed(0)}%`"
                />
              </template>
            </el-table-column>
            <template #empty>暂无项目用料数据</template>
          </el-table>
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

.filter-bar.inner {
  padding: 0 0 10px;
}

.formula {
  font-size: 12px;
  color: var(--ct-text-4);
}
</style>
