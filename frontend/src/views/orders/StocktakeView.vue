<script setup lang="ts">
/**
 * 盘点单：发起时冻结账面快照 → 录入实盘数 → 确认按差异调整库存。
 *
 * 差异以发起时的快照为准，不随期间的其他出入库变化；确认前若账面已变，
 * 后端会在明细备注里提示"账面已变为 X"，但调整额仍按快照计算。
 */
import { computed, onActivated, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { materialApi, stocktakeApi, type MaterialOption } from '../../api'
import { useMetaStore } from '../../stores/meta'
import { dt, money, orderStatus, qty } from '../../utils/format'

const route = useRoute()
const meta = useMetaStore()

// ---------------------------------------------------------------- 列表

const loading = ref(false)
const rows = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filter = reactive({
  keyword: '',
  warehouse_id: null as number | null,
  status: '' as string,
  range: null as [string, string] | null,
})

async function load() {
  loading.value = true
  try {
    const data = await stocktakeApi.list({
      keyword: filter.keyword || undefined,
      warehouse_id: filter.warehouse_id || undefined,
      status: filter.status || undefined,
      start: filter.range?.[0],
      end: filter.range?.[1],
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

function search() {
  page.value = 1
  load()
}

function reset() {
  Object.assign(filter, { keyword: '', warehouse_id: null, status: '', range: null })
  search()
}

function applyQuery() {
  const keyword = (route.query.keyword as string) || ''
  const status = (route.query.status as string) || ''
  let changed = false
  if (keyword && keyword !== filter.keyword) {
    filter.keyword = keyword
    changed = true
  }
  if (status && status !== filter.status) {
    filter.status = status
    changed = true
  }
  if (changed) search()
}

// ---------------------------------------------------------------- 发起盘点

const createVisible = ref(false)
const creating = ref(false)
const createForm = reactive({
  warehouse_id: null as number | null,
  material_ids: [] as number[],
  whole: true,
  remark: '',
})
const materialOptions = ref<MaterialOption[]>([])
/** 材料参考价，用于把差异数量折算成金额量级 */
const priceMap = ref<Record<number, number>>({})

async function loadPriceMap() {
  if (Object.keys(priceMap.value).length) return
  const list = await materialApi.options({ limit: 500 })
  const map: Record<number, number> = {}
  for (const item of list) map[Number(item.value)] = Number(item.ref_price) || 0
  priceMap.value = map
}

async function openCreate() {
  await meta.load()
  createForm.warehouse_id = meta.warehouses.length ? Number(meta.warehouses[0].value) : null
  createForm.material_ids = []
  createForm.whole = true
  createForm.remark = ''
  createVisible.value = true
  await loadMaterials()
}

async function loadMaterials() {
  if (!createForm.warehouse_id) {
    materialOptions.value = []
    return
  }
  // 只列该仓库有库存的材料，空仓库发起盘点没有意义
  materialOptions.value = await materialApi.options({
    warehouse_id: createForm.warehouse_id,
    only_available: true,
    limit: 500,
  })
  createForm.material_ids = []
}

async function submitCreate() {
  if (!createForm.warehouse_id) {
    ElMessage.warning('请选择要盘点的仓库')
    return
  }
  if (!createForm.whole && createForm.material_ids.length === 0) {
    ElMessage.warning('请选择要盘点的材料，或改为整仓盘点')
    return
  }
  creating.value = true
  try {
    const order = await stocktakeApi.create({
      warehouse_id: createForm.warehouse_id,
      material_ids: createForm.whole ? null : createForm.material_ids,
      remark: createForm.remark,
    })
    createVisible.value = false
    ElMessage.success(`已发起盘点 ${order.order_no}，请录入实盘数`)
    await load()
    await openEntry(order)
  } finally {
    creating.value = false
  }
}

// ---------------------------------------------------------------- 录入实盘

const entryVisible = ref(false)
const entryLoading = ref(false)
const entrySaving = ref(false)
const entryOrder = ref<any>(null)
const entryRows = ref<any[]>([])

async function openEntry(row: any) {
  entryVisible.value = true
  entryLoading.value = true
  entryOrder.value = null
  entryRows.value = []
  try {
    const detail = await stocktakeApi.detail(row.id)
    entryOrder.value = detail
    entryRows.value = (detail.items || []).map((item: any) => ({
      ...item,
      actual_qty: Number(item.actual_qty),
    }))
  } finally {
    entryLoading.value = false
  }
}

function diffOf(row: any) {
  return (Number(row.actual_qty) || 0) - Number(row.book_qty)
}

const entryDiffCount = computed(() => entryRows.value.filter((row) => Math.abs(diffOf(row)) > 0.0001).length)
/** 差异金额只是量级参考，用材料参考价估算；盘点单本身不产生金额账。 */
const entryDiffAmount = computed(() =>
  entryRows.value.reduce((sum, row) => sum + diffOf(row) * (priceMap.value[Number(row.material_id)] || 0), 0),
)
const entryReadonly = computed(() => entryOrder.value?.status !== 'draft')

async function saveEntry() {
  if (!entryOrder.value) return
  entrySaving.value = true
  try {
    await stocktakeApi.saveItems(
      entryOrder.value.id,
      entryRows.value.map((row) => ({ material_id: row.material_id, actual_qty: Number(row.actual_qty) || 0 })),
    )
    ElMessage.success('实盘数已保存')
    await load()
    entryVisible.value = false
  } finally {
    entrySaving.value = false
  }
}

async function confirmEntry() {
  if (!entryOrder.value) return
  const diffCount = entryDiffCount.value
  try {
    await ElMessageBox.confirm(
      diffCount > 0
        ? `本单有 ${diffCount} 种材料存在差异，确认后将按差异调整库存并生成盘点流水。确定确认吗？`
        : '本单账实相符，确认后将标记为已完成，不产生库存变动。确定确认吗？',
      '确认盘点',
      { confirmButtonText: '确认', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  // 先落盘再确认，避免用户改完直接点确认导致实盘数丢失
  await stocktakeApi.saveItems(
    entryOrder.value.id,
    entryRows.value.map((row) => ({ material_id: row.material_id, actual_qty: Number(row.actual_qty) || 0 })),
  )
  await stocktakeApi.confirm(entryOrder.value.id)
  ElMessage.success('盘点已确认，库存已按差异调整')
  entryVisible.value = false
  load()
}

// ---------------------------------------------------------------- 详情与操作

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<any>(null)

async function openDetail(row: any) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await stocktakeApi.detail(row.id)
  } finally {
    detailLoading.value = false
  }
}

async function doVoid(row: any) {
  try {
    await ElMessageBox.confirm(`作废「${row.order_no}」会回退已写入的盘点调整。确定作废吗？`, '作废盘点', {
      confirmButtonText: '作废',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  await stocktakeApi.void(row.id)
  ElMessage.success('已作废，库存已回退')
  load()
}

async function doRemove(row: any) {
  try {
    await ElMessageBox.confirm(`删除草稿「${row.order_no}」后不可恢复。确定删除吗？`, '删除草稿', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  await stocktakeApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(async () => {
  await meta.load()
  loadPriceMap().catch(() => {})
  applyQuery()
  load()
})

onActivated(() => {
  applyQuery()
  load()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">盘点单</h2>
        <p class="page-sub">发起盘点会冻结当前账面快照，录入实盘后按差异调整库存</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">发起盘点</el-button>
      </div>
    </div>

    <div class="ct-card filter-bar">
      <el-input v-model="filter.keyword" placeholder="单号" clearable @keyup.enter="search" @clear="search" />
      <el-select v-model="filter.warehouse_id" placeholder="全部仓库" clearable @change="search">
        <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
      </el-select>
      <el-select v-model="filter.status" placeholder="全部状态" clearable @change="search">
        <el-option label="草稿" value="draft" />
        <el-option label="已确认" value="confirmed" />
        <el-option label="已作废" value="voided" />
      </el-select>
      <el-date-picker
        v-model="filter.range"
        type="daterange"
        value-format="YYYY-MM-DD"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        @change="search"
      />
      <span class="filter-grow" />
      <el-button @click="reset">重置</el-button>
      <el-button type="primary" @click="search">查询</el-button>
    </div>

    <div class="table-card" v-loading="loading">
      <el-table :data="rows" size="small" :show-overflow-tooltip="true" @row-dblclick="openDetail">
        <el-table-column prop="order_no" label="单号" width="164">
          <template #default="{ row }">
            <span class="ct-num order-no" @click="openDetail(row)">{{ row.order_no }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="warehouse_name" label="盘点仓库" width="150" />
        <el-table-column label="明细" width="86" align="right">
          <template #default="{ row }">
            <span class="ct-num text-muted">{{ row.item_count }} 行</span>
          </template>
        </el-table-column>
        <el-table-column label="差异行" width="86" align="right">
          <template #default="{ row }">
            <span class="ct-num" :class="row.diff_count > 0 ? 'text-danger num-strong' : 'text-muted'">
              {{ row.diff_count }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="差异数量合计" width="120" align="right">
          <template #default="{ row }">
            <span class="ct-num" :class="row.total_diff >= 0 ? 'num-in' : 'num-out'">
              {{ row.total_diff > 0 ? '+' : '' }}{{ qty(row.total_diff) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="86">
          <template #default="{ row }">
            <span class="ct-tag" :class="`ct-tag--${orderStatus(row.status).tone}`">
              {{ orderStatus(row.status).label }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by" label="发起人" width="86" />
        <el-table-column prop="remark" label="备注" min-width="150" />
        <el-table-column label="发起时间" width="140">
          <template #default="{ row }">
            <span class="ct-num text-muted">{{ dt(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <template v-if="row.status === 'draft'">
              <el-button link type="primary" size="small" @click="openEntry(row)">录入实盘</el-button>
              <el-button link type="danger" size="small" @click="doRemove(row)">删除</el-button>
            </template>
            <el-button v-else-if="row.status === 'confirmed'" link type="danger" size="small" @click="doVoid(row)">
              作废
            </el-button>
          </template>
        </el-table-column>
        <template #empty>还没有盘点单，点右上角「发起盘点」开始</template>
      </el-table>

      <div class="pager">
        <span class="pager-total">共 <b>{{ total }}</b> 张盘点单</span>
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="sizes, prev, pager, next"
          background
          small
          @current-change="load"
          @size-change="search"
        />
      </div>
    </div>

    <!-- 发起盘点 -->
    <el-dialog v-model="createVisible" title="发起盘点" width="560px" :close-on-click-modal="false">
      <el-form label-width="96px" label-position="left">
        <el-form-item label="盘点仓库" required>
          <el-select v-model="createForm.warehouse_id" placeholder="请选择仓库" style="width: 100%" @change="loadMaterials">
            <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
          </el-select>
        </el-form-item>
        <el-form-item label="盘点范围">
          <el-radio-group v-model="createForm.whole">
            <el-radio :value="true">整仓有库存的材料</el-radio>
            <el-radio :value="false">指定材料</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="!createForm.whole" label="选择材料">
          <el-select
            v-model="createForm.material_ids"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            placeholder="可多选"
            style="width: 100%"
          >
            <el-option
              v-for="m in materialOptions"
              :key="m.value"
              :label="`${m.name} ${m.spec}`"
              :value="m.value as number"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="createForm.remark" placeholder="可不填，例如「月末盘点」" maxlength="255" />
        </el-form-item>
      </el-form>
      <div class="tip">
        发起时会按下单时的账面库存冻结快照，之后仓库继续出入库也不影响本单的差异计算。
      </div>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">发起并录入</el-button>
      </template>
    </el-dialog>

    <!-- 录入实盘 -->
    <el-dialog
      v-model="entryVisible"
      :title="entryOrder ? `录入实盘 · ${entryOrder.order_no}` : '录入实盘'"
      width="900px"
      top="6vh"
      :close-on-click-modal="false"
    >
      <div v-loading="entryLoading">
        <div class="entry-head">
          <span>{{ entryOrder?.warehouse_name }}</span>
          <span class="text-muted">共 {{ entryRows.length }} 种材料 · 差异 {{ entryDiffCount }} 种</span>
          <span class="filter-grow" />
          <span class="text-muted">差异金额约</span>
          <span class="ct-num" :class="entryDiffAmount >= 0 ? 'num-in' : 'num-out'">{{ money(entryDiffAmount) }}</span>
        </div>

        <el-table :data="entryRows" size="small" :max-height="420" class="dialog-table">
          <el-table-column prop="material_code" label="编码" width="110" />
          <el-table-column prop="material_name" label="材料" min-width="130" />
          <el-table-column prop="spec" label="规格" min-width="130" />
          <el-table-column label="账面" width="96" align="right">
            <template #default="{ row }">
              <span class="ct-num">{{ qty(row.book_qty) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="实盘" width="150">
            <template #default="{ row }">
              <el-input-number
                v-model="row.actual_qty"
                :min="0"
                :precision="2"
                :step="1"
                controls-position="right"
                size="small"
                :disabled="entryReadonly"
              />
            </template>
          </el-table-column>
          <el-table-column label="差异" width="110" align="right">
            <template #default="{ row }">
              <span
                class="ct-num num-strong"
                :class="diffOf(row) > 0 ? 'num-in' : diffOf(row) < 0 ? 'num-out' : 'text-muted'"
              >
                {{ diffOf(row) > 0 ? '+' : '' }}{{ qty(diffOf(row)) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="单位" width="64">
            <template #default="{ row }"><span class="text-muted">{{ row.unit }}</span></template>
          </el-table-column>
          <el-table-column prop="remark" label="提示" min-width="140">
            <template #default="{ row }">
              <span class="text-muted">{{ row.remark || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <template #footer>
        <el-button @click="entryVisible = false">关闭</el-button>
        <template v-if="!entryReadonly">
          <el-button :loading="entrySaving" @click="saveEntry">保存实盘数</el-button>
          <el-button type="primary" @click="confirmEntry">保存并确认</el-button>
        </template>
      </template>
    </el-dialog>

    <!-- 详情 -->
    <el-drawer v-model="detailVisible" title="盘点单详情" size="720px">
      <div v-loading="detailLoading">
        <template v-if="detail">
          <div class="entry-head">
            <span class="detail-no ct-num">{{ detail.order_no }}</span>
            <span class="ct-tag" :class="`ct-tag--${orderStatus(detail.status).tone}`">
              {{ orderStatus(detail.status).label }}
            </span>
          </div>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="盘点仓库">{{ detail.warehouse_name }}</el-descriptions-item>
            <el-descriptions-item label="发起人">{{ detail.created_by || '—' }}</el-descriptions-item>
            <el-descriptions-item label="发起时间">{{ dt(detail.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="确认人">{{ detail.confirmed_by || '—' }}</el-descriptions-item>
            <el-descriptions-item label="确认时间">{{ dt(detail.confirmed_at) }}</el-descriptions-item>
            <el-descriptions-item label="差异行">{{ detail.diff_count }}</el-descriptions-item>
            <el-descriptions-item label="备注" :span="2">{{ detail.remark || '—' }}</el-descriptions-item>
          </el-descriptions>

          <div class="items-head">
            <span class="items-title">盘点明细</span>
          </div>
          <el-table :data="detail.items" size="small" :show-overflow-tooltip="true" :max-height="420">
            <el-table-column prop="material_code" label="编码" width="110" />
            <el-table-column prop="material_name" label="材料" min-width="130" />
            <el-table-column prop="spec" label="规格" min-width="130" />
            <el-table-column label="账面" width="96" align="right">
              <template #default="{ row }"><span class="ct-num">{{ qty(row.book_qty) }}</span></template>
            </el-table-column>
            <el-table-column label="实盘" width="96" align="right">
              <template #default="{ row }"><span class="ct-num">{{ qty(row.actual_qty) }}</span></template>
            </el-table-column>
            <el-table-column label="差异" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong" :class="row.diff_qty > 0 ? 'num-in' : row.diff_qty < 0 ? 'num-out' : 'text-muted'">
                  {{ row.diff_qty > 0 ? '+' : '' }}{{ qty(row.diff_qty) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="单位" width="60">
              <template #default="{ row }"><span class="text-muted">{{ row.unit }}</span></template>
            </el-table-column>
          </el-table>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.order-no {
  color: var(--ct-primary);
  cursor: pointer;
}

.order-no:hover {
  text-decoration: underline;
}

.tip {
  margin-top: -4px;
  padding: 8px 12px;
  border-radius: var(--ct-radius-sm);
  background: var(--ct-primary-light);
  color: var(--ct-primary-active);
  font-size: 12px;
  line-height: 1.7;
}

.entry-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--ct-text-2);
}

.items-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 14px 0 8px;
}

.items-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--ct-text-1);
}

.detail-no {
  font-size: 16px;
  font-weight: 500;
}
</style>
