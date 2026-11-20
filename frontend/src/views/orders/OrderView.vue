<script setup lang="ts">
/**
 * 入库 / 出库 / 移库三类单据共用一个页面。
 *
 * 三者的差别只在头字段（供应商 / 项目 / 移出移入仓）与接口路径，
 * 列表结构、明细录入、确认与作废流程完全一致，所以用一份实现 + 配置区分，
 * 避免三份几乎相同的代码各自演化出不一致的行为。
 */
import { computed, onActivated, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { inboundApi, materialApi, outboundApi, transferApi, type MaterialOption } from '../../api'
import { useMetaStore } from '../../stores/meta'
import { dt, money, orderStatus, qty } from '../../utils/format'
import { detectFileKind, parseInboundFile, type CandidateRow, type FileKind, type ParseResult } from '../../utils/parseInboundFile'
import { matchMaterial, type MatchSuggestion } from '../../utils/matchMaterial'

type Kind = 'inbound' | 'outbound' | 'transfer'

const props = defineProps<{ kind: Kind }>()
const route = useRoute()
const meta = useMetaStore()

const CONF = {
  inbound: {
    title: '入库单',
    desc: '材料进入仓库的登记凭证，确认后写入库存并生成入库流水',
    api: inboundApi,
    createLabel: '新增入库',
    warehouseLabel: '入库仓库',
    partyLabel: '供应商',
    typeLabel: '入库类型',
    dictType: 'inbound_type',
    defaultType: 'purchase',
    showProject: false,
    showTransfer: false,
  },
  outbound: {
    title: '出库单',
    desc: '材料离开仓库的凭证，项目领用时需指定项目；确认前校验可用量',
    api: outboundApi,
    createLabel: '新增出库',
    warehouseLabel: '出库仓库',
    partyLabel: '项目',
    typeLabel: '出库类型',
    dictType: 'outbound_type',
    defaultType: 'project',
    showProject: true,
    showTransfer: false,
  },
  transfer: {
    title: '移库单',
    desc: '同一批材料在两个仓库之间转移，总量守恒，不计入消耗',
    api: transferApi,
    createLabel: '新增移库',
    warehouseLabel: '移出仓库',
    partyLabel: '',
    typeLabel: '移库原因',
    dictType: 'transfer_reason',
    defaultType: 'allocate',
    showProject: false,
    showTransfer: true,
  },
} as const

const conf = computed(() => CONF[props.kind])
const isTransfer = computed(() => props.kind === 'transfer')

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

function listParams() {
  const params: Record<string, unknown> = {
    keyword: filter.keyword || undefined,
    warehouse_id: filter.warehouse_id || undefined,
    status: filter.status || undefined,
    start: filter.range?.[0],
    end: filter.range?.[1],
    page: page.value,
    page_size: pageSize.value,
  }
  if (props.kind === 'inbound' && filter.status) params.status = filter.status
  return params
}

async function load() {
  loading.value = true
  try {
    const data = await conf.value.api.list(listParams())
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

/** 从驾驶舱或流水跳进来时带单号，直接筛出那一条。 */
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

watch(() => props.kind, () => {
  Object.assign(filter, { keyword: '', warehouse_id: null, status: '', range: null })
  page.value = 1
  load()
})

// ---------------------------------------------------------------- 表单

interface FormRow {
  material_id: number | null
  qty: number
  unit_price: number
  remark: string
}

const dialog = reactive({
  visible: false,
  editId: 0,
  submitting: false,
})

const form = reactive({
  warehouse_id: null as number | null,
  to_warehouse_id: null as number | null,
  in_type: 'purchase',
  out_type: 'project',
  project_id: null as number | null,
  supplier: '',
  reason: 'allocate',
  remark: '',
  items: [] as FormRow[],
})

const materialOptions = ref<MaterialOption[]>([])
const materialLoading = ref(false)

const materialMap = computed(() => {
  const map = new Map<number, MaterialOption>()
  for (const item of materialOptions.value) map.set(Number(item.value), item)
  return map
})

async function loadMaterialOptions() {
  const warehouseId = form.warehouse_id
  if (!warehouseId) {
    materialOptions.value = []
    return
  }
  materialLoading.value = true
  try {
    materialOptions.value = await materialApi.options({
      warehouse_id: warehouseId,
      // 出库与移库只能选有可用量的材料；入库不做限制
      only_available: props.kind !== 'inbound',
      limit: 500,
    })
  } finally {
    materialLoading.value = false
  }
}

function resetForm() {
  Object.assign(form, {
    warehouse_id: meta.warehouses.length ? Number(meta.warehouses[0].value) : null,
    to_warehouse_id: null,
    in_type: 'purchase',
    out_type: 'project',
    project_id: null,
    supplier: '',
    reason: 'allocate',
    remark: '',
    items: [],
  })
  dialog.editId = 0
}

function emptyRow(): FormRow {
  return { material_id: null, qty: 1, unit_price: 0, remark: '' }
}

function addRow() {
  form.items.push(emptyRow())
}

function removeRow(index: number) {
  form.items.splice(index, 1)
}

function onMaterialChange(row: FormRow) {
  const material = row.material_id ? materialMap.value.get(row.material_id) : null
  if (material) {
    // 单价留空时用参考价，避免出现零金额单据
    if (!row.unit_price) row.unit_price = material.ref_price
    if (!row.qty || row.qty <= 0) row.qty = 1
  }
}

function rowAmount(row: FormRow) {
  return (Number(row.qty) || 0) * (Number(row.unit_price) || 0)
}

const formAmount = computed(() => form.items.reduce((sum, row) => sum + rowAmount(row), 0))
const formRowCount = computed(() => form.items.filter((row) => row.material_id).length)

async function openCreate() {
  resetForm()
  form.items = [emptyRow()]
  dialog.visible = true
  await meta.load()
  if (form.warehouse_id) await loadMaterialOptions()
}

async function openEdit(row: any) {
  const detail = await conf.value.api.detail(row.id)
  resetForm()
  dialog.editId = detail.id
  form.warehouse_id = detail.warehouse_id ?? detail.from_warehouse_id ?? null
  form.to_warehouse_id = detail.to_warehouse_id ?? null
  form.in_type = detail.in_type || 'purchase'
  form.out_type = detail.out_type || 'project'
  form.project_id = detail.project_id ?? null
  form.supplier = detail.supplier || ''
  form.reason = detail.reason || 'allocate'
  form.remark = detail.remark || ''
  form.items = (detail.items || []).map((item: any) => ({
    material_id: item.material_id,
    qty: item.qty,
    unit_price: item.unit_price,
    remark: item.remark || '',
  }))
  if (form.items.length === 0) form.items = [emptyRow()]
  dialog.visible = true
  await loadMaterialOptions()
}

async function onWarehouseChange() {
  await loadMaterialOptions()
  // 仓库变了，已选材料的可用量随之失效，清掉以免误提交
  if (props.kind !== 'inbound') {
    for (const row of form.items) row.material_id = null
  }
}

function validateForm(): string {
  if (!form.warehouse_id) return `请选择${conf.value.warehouseLabel}`
  if (isTransfer.value) {
    if (!form.to_warehouse_id) return '请选择移入仓库'
    if (form.to_warehouse_id === form.warehouse_id) return '移出仓库与移入仓库不能相同'
  }
  if (props.kind === 'outbound' && form.out_type === 'project' && !form.project_id) {
    return '项目领用需要选择项目'
  }
  const valid = form.items.filter((row) => row.material_id && Number(row.qty) > 0)
  if (valid.length === 0) return '请至少录入一行明细，并填写数量'
  const ids = valid.map((row) => row.material_id)
  if (new Set(ids).size !== ids.length) return '同一材料在一张单据中只能出现一行，请合并数量'

  if (props.kind !== 'inbound') {
    for (const row of valid) {
      const material = materialMap.value.get(Number(row.material_id))
      if (material && material.available !== null) {
        // 前端先拦一道，后端仍会强校验并回滚整单
        if (Number(row.qty) > Number(material.available)) {
          return `「${material.name} ${material.spec}」超出可用量 ${qty(material.available)} ${material.unit}`
        }
      }
    }
  }
  return ''
}

function buildPayload(confirm: boolean) {
  const items = form.items
    .filter((row) => row.material_id && Number(row.qty) > 0)
    .map((row) => ({
      material_id: row.material_id,
      qty: Number(row.qty),
      unit_price: Number(row.unit_price) || 0,
      remark: row.remark || '',
    }))

  if (props.kind === 'inbound') {
    return {
      warehouse_id: form.warehouse_id,
      in_type: form.in_type,
      supplier: form.supplier,
      remark: form.remark,
      items,
      confirm,
    }
  }
  if (props.kind === 'outbound') {
    return {
      warehouse_id: form.warehouse_id,
      out_type: form.out_type,
      project_id: form.out_type === 'project' ? form.project_id : null,
      remark: form.remark,
      items,
      confirm,
    }
  }
  return {
    from_warehouse_id: form.warehouse_id,
    to_warehouse_id: form.to_warehouse_id,
    reason: form.reason,
    remark: form.remark,
    items,
    confirm,
  }
}

async function submit(confirm: boolean) {
  const error = validateForm()
  if (error) {
    ElMessage.warning(error)
    return
  }
  dialog.submitting = true
  try {
    const payload = buildPayload(confirm)
    if (dialog.editId) {
      await conf.value.api.update(dialog.editId, payload)
      ElMessage.success(confirm ? '已保存并确认' : '草稿已保存')
    } else {
      await conf.value.api.create(payload)
      ElMessage.success(confirm ? `${conf.value.title}已确认，库存已更新` : '草稿已保存，确认后才影响库存')
    }
    dialog.visible = false
    load()
  } finally {
    dialog.submitting = false
  }
}

// ---------------------------------------------------------------- 图表采集填充（仅入库）

interface PreviewRow extends FormRow {
  key: number
  rawName: string
  rawCode: string
  score: number
  reason: MatchSuggestion['reason']
}

const capture = reactive({
  visible: false,
  parsing: false,
  fileName: '',
  fileKind: '' as FileKind | '',
  result: null as ParseResult | null,
  rows: [] as PreviewRow[],
})

const captureFileRef = ref<HTMLInputElement | null>(null)
let previewKeySeq = 0

function openCapture() {
  capture.visible = true
  capture.parsing = false
  capture.fileName = ''
  capture.fileKind = ''
  capture.result = null
  capture.rows = []
  if (captureFileRef.value) captureFileRef.value.value = ''
}

async function onCaptureFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const kind = detectFileKind(file)
  if (!kind) {
    ElMessage.warning('仅支持 Excel（.xlsx/.xls/.csv）、PDF（.pdf）或图片（.png/.jpg/.jpeg）')
    return
  }
  capture.parsing = true
  capture.fileName = file.name
  capture.fileKind = kind
  capture.result = null
  capture.rows = []
  try {
    const result = await parseInboundFile(file, kind)
    capture.result = result
    // 逐行做材料匹配，单价留空时带出参考价。
    capture.rows = result.rows.map((r: CandidateRow) => {
      const suggestion = matchMaterial(r, materialOptions.value)
      const material = suggestion.material
      return {
        key: ++previewKeySeq,
        rawName: r.material_name || r.code || '(未识别名称)',
        rawCode: r.code,
        material_id: material ? Number(material.value) : null,
        qty: r.qty ?? 1,
        unit_price: r.unit_price ?? material?.ref_price ?? 0,
        remark: (r.spec ? `规格:${r.spec} ` : '') + (r.remark || ''),
        score: suggestion.score,
        reason: suggestion.reason,
      } as PreviewRow
    })
    if (capture.rows.length === 0) {
      ElMessage.warning('文件已读取，但没识别出明细行。请查看下方文本，手动核对录入。')
    } else {
      const matched = capture.rows.filter((r) => r.material_id).length
      ElMessage.success(`识别完成：${capture.rows.length} 行，匹配到材料 ${matched} 行`)
    }
  } catch (err: any) {
    ElMessage.error(`解析失败：${err?.message || err}`)
  } finally {
    capture.parsing = false
  }
}

/** 预览行里用户手动改选材料后，更新匹配提示与参考价。 */
function onPreviewMaterialChange(row: PreviewRow) {
  const material = row.material_id ? materialMap.value.get(row.material_id) : null
  if (material) {
    row.reason = '名称包含'
    row.score = 1
    if (!row.unit_price) row.unit_price = material.ref_price
  }
}

function confirmCapture() {
  const valid = capture.rows.filter((r) => r.material_id && Number(r.qty) > 0)
  if (valid.length === 0) {
    ElMessage.warning('预览表里还没有可填入的明细行，请先选择材料并填写数量')
    return
  }
  // 合并同一材料的重复行，数量相加，避免触发"同材料只能一行"的校验。
  const merged = new Map<number, FormRow>()
  for (const r of valid) {
    const id = Number(r.material_id)
    const exist = merged.get(id)
    if (exist) {
      exist.qty = Number(exist.qty) + Number(r.qty)
    } else {
      merged.set(id, {
        material_id: id,
        qty: Number(r.qty),
        unit_price: Number(r.unit_price) || 0,
        remark: r.remark || '',
      })
    }
  }
  form.items = Array.from(merged.values())
  capture.visible = false
  ElMessage.success(`已将 ${merged.size} 种材料填入明细，请核对后保存`)
}

// ---------------------------------------------------------------- 详情

const detailVisible = ref(false)
const detail = ref<any>(null)
const detailLoading = ref(false)

async function openDetail(row: any) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await conf.value.api.detail(row.id)
  } finally {
    detailLoading.value = false
  }
}

// ---------------------------------------------------------------- 操作

async function doConfirm(row: any) {
  try {
    await ElMessageBox.confirm(
      `确认后「${row.order_no}」将写入库存并生成流水，如发现录错可撤销回草稿重填。确定确认吗？`,
      '确认单据',
      { confirmButtonText: '确认', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await conf.value.api.confirm(row.id)
  ElMessage.success('已确认，库存已更新')
  load()
}

async function doRecall(row: any) {
  try {
    await ElMessageBox.confirm(
      `撤销「${row.order_no}」会把已写入的库存按原单冲正，单据退回草稿，改完可以重新确认。确定撤销吗？`,
      '撤销确认',
      { confirmButtonText: '撤销', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await conf.value.api.recall(row.id)
  ElMessage.success('已撤销，单据回到草稿，库存已冲正')
  load()
}

async function doVoid(row: any) {
  try {
    await ElMessageBox.confirm(
      `作废「${row.order_no}」会自动冲正已写入的库存，单据保留可查。确定作废吗？`,
      '作废单据',
      { confirmButtonText: '作废', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await conf.value.api.void(row.id)
  ElMessage.success('已作废，库存已冲正')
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
  await conf.value.api.remove(row.id)
  ElMessage.success('已删除')
  load()
}

function partyText(row: any) {
  if (props.kind === 'inbound') return row.supplier || '—'
  if (props.kind === 'outbound') return row.project_name || '—'
  return `${row.from_warehouse_name} → ${row.to_warehouse_name}`
}

function typeText(row: any) {
  if (props.kind === 'inbound') return meta.label('inbound_type', row.in_type)
  if (props.kind === 'outbound') return meta.label('outbound_type', row.out_type)
  return meta.label('transfer_reason', row.reason)
}

// ---------------------------------------------------------------- 初始化

onMounted(async () => {
  await meta.load()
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
        <h2 class="page-title">{{ conf.title }}</h2>
        <p class="page-sub">{{ conf.desc }}</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">{{ conf.createLabel }}</el-button>
      </div>
    </div>

    <div class="ct-card filter-bar">
      <el-input
        v-model="filter.keyword"
        :placeholder="kind === 'inbound' ? '单号 / 供应商' : '单号'"
        clearable
        @keyup.enter="search"
        @clear="search"
      />
      <el-select v-model="filter.warehouse_id" :placeholder="isTransfer ? '全部仓库' : '全部仓库'" clearable @change="search">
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
        <el-table-column v-if="!isTransfer" prop="warehouse_name" :label="conf.warehouseLabel" width="130" />
        <el-table-column v-else label="移出 → 移入" min-width="230">
          <template #default="{ row }">
            <span>{{ row.from_warehouse_name }}</span>
            <span class="arrow">→</span>
            <span>{{ row.to_warehouse_name }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="conf.typeLabel" width="110">
          <template #default="{ row }">{{ typeText(row) }}</template>
        </el-table-column>
        <el-table-column :label="conf.partyLabel || '往来'" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ partyText(row) }}</template>
        </el-table-column>
        <el-table-column label="明细" width="80" align="right">
          <template #default="{ row }">
            <span class="ct-num text-muted">{{ row.item_count }} 行</span>
          </template>
        </el-table-column>
        <el-table-column label="金额" width="130" align="right">
          <template #default="{ row }">
            <span class="ct-num num-strong">{{ money(row.total_amount) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="86">
          <template #default="{ row }">
            <span class="ct-tag" :class="`ct-tag--${orderStatus(row.status).tone}`">
              {{ orderStatus(row.status).label }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by" label="制单人" width="86" />
        <el-table-column label="制单时间" width="140">
          <template #default="{ row }">
            <span class="ct-num text-muted">{{ dt(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="212" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <template v-if="row.status === 'draft'">
              <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
              <el-button link type="success" size="small" @click="doConfirm(row)">确认</el-button>
              <el-button link type="danger" size="small" @click="doRemove(row)">删除</el-button>
            </template>
            <template v-else-if="row.status === 'confirmed'">
              <el-button link type="warning" size="small" @click="doRecall(row)">撤销</el-button>
              <el-button link type="danger" size="small" @click="doVoid(row)">作废</el-button>
            </template>
          </template>
        </el-table-column>
        <template #empty>还没有单据，点右上角「{{ conf.createLabel }}」开始</template>
      </el-table>

      <div class="pager">
        <span class="pager-total">共 <b>{{ total }}</b> 张{{ conf.title }}</span>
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

    <!-- 新建 / 编辑 -->
    <el-dialog
      v-model="dialog.visible"
      :title="dialog.editId ? `编辑${conf.title}` : conf.createLabel"
      width="1040px"
      top="6vh"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form label-width="88px" label-position="left">
        <div class="form-grid">
          <el-form-item :label="conf.warehouseLabel" required>
            <el-select v-model="form.warehouse_id" placeholder="请选择仓库" filterable @change="onWarehouseChange">
              <el-option v-for="w in meta.warehouses" :key="w.value" :label="w.label" :value="w.value as number" />
            </el-select>
          </el-form-item>

          <el-form-item v-if="isTransfer" label="移入仓库" required>
            <el-select v-model="form.to_warehouse_id" placeholder="请选择移入仓库" filterable>
              <el-option
                v-for="w in meta.warehouses.filter((x) => Number(x.value) !== form.warehouse_id)"
                :key="w.value"
                :label="w.label"
                :value="w.value as number"
              />
            </el-select>
          </el-form-item>

          <el-form-item v-else :label="conf.typeLabel">
            <el-select v-if="kind === 'inbound'" v-model="form.in_type">
              <el-option v-for="o in meta.options('inbound_type')" :key="o.value" :label="o.label" :value="o.value" />
            </el-select>
            <el-select v-else-if="kind === 'outbound'" v-model="form.out_type">
              <el-option v-for="o in meta.options('outbound_type')" :key="o.value" :label="o.label" :value="o.value" />
            </el-select>
            <el-select v-else v-model="form.reason">
              <el-option v-for="o in meta.options('transfer_reason')" :key="o.value" :label="o.label" :value="o.value" />
            </el-select>
          </el-form-item>

          <el-form-item v-if="kind === 'inbound'" label="供应商">
            <el-input v-model="form.supplier" placeholder="可不填" maxlength="128" />
          </el-form-item>

          <el-form-item v-if="kind === 'outbound' && form.out_type === 'project'" label="领用项目" required>
            <el-select v-model="form.project_id" placeholder="请选择项目" filterable>
              <el-option v-for="p in meta.projects" :key="p.value" :label="p.label" :value="p.value as number" />
            </el-select>
          </el-form-item>

          <el-form-item label="备注">
            <el-input v-model="form.remark" placeholder="可不填，最多 255 字" maxlength="255" />
          </el-form-item>
        </div>
      </el-form>

      <div class="items-head">
        <span class="items-title">明细</span>
        <span class="items-note">
          {{ kind === 'inbound' ? '单价留空按材料参考价' : '可用量不足时整单会被拒绝' }}
        </span>
        <span class="filter-grow" />
        <el-button v-if="kind === 'inbound'" size="small" type="primary" plain @click="openCapture">
          图表采集填充
        </el-button>
        <el-button size="small" @click="addRow">加一行</el-button>
      </div>

      <el-table :data="form.items" size="small" class="dialog-table" :max-height="300">
        <el-table-column label="材料" min-width="240">
          <template #default="{ row }">
            <el-select
              v-model="row.material_id"
              placeholder="选择材料"
              filterable
              :loading="materialLoading"
              @change="onMaterialChange(row)"
            >
              <el-option
                v-for="m in materialOptions"
                :key="m.value"
                :label="`${m.name} ${m.spec}`.trim()"
                :value="m.value as number"
              >
                <span class="opt-main">{{ m.name }} {{ m.spec }}</span>
                <span class="opt-sub">
                  {{ m.code }}
                  <template v-if="m.available !== null"> · 可用 {{ qty(m.available) }}{{ m.unit }}</template>
                </span>
              </el-option>
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="数量" width="190">
          <template #default="{ row }">
            <el-input-number
              v-model="row.qty"
              :min="0"
              :precision="2"
              :step="1"
              controls-position="right"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column label="单位" width="64">
          <template #default="{ row }">
            <span class="text-muted">{{ row.material_id ? materialMap.get(row.material_id)?.unit || '—' : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="单价" width="190">
          <template #default="{ row }">
            <el-input-number
              v-model="row.unit_price"
              :min="0"
              :precision="2"
              :step="1"
              controls-position="right"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column label="金额" width="110" align="right">
          <template #default="{ row }">
            <span class="ct-num">{{ money(rowAmount(row)) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="备注" min-width="120">
          <template #default="{ row }">
            <el-input v-model="row.remark" size="small" placeholder="可不填" />
          </template>
        </el-table-column>
        <el-table-column width="56" align="center">
          <template #default="{ $index }">
            <el-button link type="danger" size="small" @click="removeRow($index)">删</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="items-foot">
        <span>共 {{ formRowCount }} 种材料</span>
        <span class="filter-grow" />
        <span>合计金额</span>
        <span class="amount ct-num">{{ money(formAmount) }}</span>
      </div>

      <template #footer>
        <el-button @click="dialog.visible = false">取消</el-button>
        <el-button :loading="dialog.submitting" @click="submit(false)">保存草稿</el-button>
        <el-button type="primary" :loading="dialog.submitting" @click="submit(true)">保存并确认</el-button>
      </template>
    </el-dialog>

    <!-- 图表采集填充：上传文件 → 解析 → 预览确认 → 填入明细 -->
    <el-dialog
      v-model="capture.visible"
      title="图表采集填充"
      width="960px"
      top="8vh"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <div class="capture-upload">
        <input
          ref="captureFileRef"
          type="file"
          accept=".xlsx,.xls,.csv,.pdf,.png,.jpg,.jpeg,.bmp,.webp"
          class="capture-file-input"
          @change="onCaptureFile"
        />
        <el-button :loading="capture.parsing" @click="captureFileRef?.click()">
          {{ capture.fileName ? '重新选择文件' : '选择文件' }}
        </el-button>
        <span class="capture-hint">
          支持 Excel / PDF / 图片（图片识别需几秒，首次加载 OCR 稍慢）
        </span>
      </div>

      <div v-if="capture.parsing" class="capture-status" v-loading="true">
        正在解析「{{ capture.fileName }}」，图片识别通常需要 3~10 秒…
      </div>

      <template v-if="capture.result && !capture.parsing">
        <div class="capture-summary">
          文件「{{ capture.fileName }}」识别出 <b>{{ capture.rows.length }}</b> 行。
          请核对材料与数量，未匹配的材料请手动选择；确认后填入下方入库明细。
        </div>

        <el-alert
          v-for="(w, i) in capture.result.warnings"
          :key="i"
          :title="w"
          type="warning"
          :closable="false"
          show-icon
          class="capture-warning"
        />

        <el-table :data="capture.rows" size="small" class="dialog-table" :max-height="320">
          <el-table-column label="识别内容" min-width="170">
            <template #default="{ row }">
              <span>{{ row.rawName }}</span>
              <span v-if="row.rawCode" class="capture-code">{{ row.rawCode }}</span>
            </template>
          </el-table-column>
          <el-table-column label="匹配材料" min-width="230">
            <template #default="{ row }">
              <el-select
                v-model="row.material_id"
                placeholder="请选择材料"
                filterable
                clearable
                size="small"
                @change="onPreviewMaterialChange(row)"
              >
                <el-option
                  v-for="m in materialOptions"
                  :key="m.value"
                  :label="`${m.name} ${m.spec}`.trim()"
                  :value="m.value as number"
                />
              </el-select>
              <div v-if="row.material_id" class="capture-match" :class="{ 'capture-match--low': row.score < 0.7 }">
                {{ row.reason }} · 置信 {{ Math.round(row.score * 100) }}%
              </div>
            </template>
          </el-table-column>
          <el-table-column label="数量" width="150">
            <template #default="{ row }">
              <el-input-number v-model="row.qty" :min="0" :precision="2" :step="1" controls-position="right" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="单价" width="150">
            <template #default="{ row }">
              <el-input-number v-model="row.unit_price" :min="0" :precision="2" :step="1" controls-position="right" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="备注/规格" min-width="150">
            <template #default="{ row }">
              <el-input v-model="row.remark" size="small" placeholder="可不填" />
            </template>
          </el-table-column>
          <el-table-column width="52" align="center">
            <template #default="{ $index }">
              <el-button link type="danger" size="small" @click="capture.rows.splice($index, 1)">删</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div class="capture-raw">
          <el-collapse>
            <el-collapse-item title="查看文件提取的原始文本">
              <pre class="capture-raw-text">{{ capture.result.plainText || '（无文本）' }}</pre>
            </el-collapse-item>
          </el-collapse>
        </div>
      </template>

      <template #footer>
        <el-button @click="capture.visible = false">取消</el-button>
        <el-button
          v-if="capture.result && !capture.parsing"
          type="primary"
          @click="confirmCapture"
        >
          确认填入明细
        </el-button>
      </template>
    </el-dialog>

    <!-- 详情 -->
    <el-drawer v-model="detailVisible" :title="`${conf.title}详情`" size="720px">
      <div v-loading="detailLoading" class="detail">
        <template v-if="detail">
          <div class="detail-head">
            <div class="detail-no ct-num">{{ detail.order_no }}</div>
            <span class="ct-tag" :class="`ct-tag--${orderStatus(detail.status).tone}`">
              {{ orderStatus(detail.status).label }}
            </span>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item v-if="!isTransfer" :label="conf.warehouseLabel">
              {{ detail.warehouse_name }}
            </el-descriptions-item>
            <el-descriptions-item v-else label="移出仓库">{{ detail.from_warehouse_name }}</el-descriptions-item>
            <el-descriptions-item v-if="isTransfer" label="移入仓库">{{ detail.to_warehouse_name }}</el-descriptions-item>
            <el-descriptions-item :label="conf.typeLabel">{{ typeText(detail) }}</el-descriptions-item>
            <el-descriptions-item v-if="kind === 'inbound'" label="供应商">{{ detail.supplier || '—' }}</el-descriptions-item>
            <el-descriptions-item v-if="kind === 'outbound'" label="领用项目">{{ detail.project_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="制单人">{{ detail.created_by || '—' }}</el-descriptions-item>
            <el-descriptions-item label="制单时间">{{ dt(detail.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="确认人">{{ detail.confirmed_by || '—' }}</el-descriptions-item>
            <el-descriptions-item label="确认时间">{{ dt(detail.confirmed_at) }}</el-descriptions-item>
            <el-descriptions-item label="备注" :span="2">{{ detail.remark || '—' }}</el-descriptions-item>
            <el-descriptions-item v-if="detail.voided_at" label="作废时间" :span="2">
              {{ dt(detail.voided_at) }}
            </el-descriptions-item>
          </el-descriptions>

          <div class="items-head">
            <span class="items-title">明细</span>
            <span class="items-note">共 {{ detail.item_count }} 行</span>
          </div>

          <el-table :data="detail.items" size="small" :show-overflow-tooltip="true">
            <el-table-column prop="material_code" label="编码" width="110" />
            <el-table-column prop="material_name" label="材料" min-width="140" />
            <el-table-column prop="spec" label="规格" min-width="140" />
            <el-table-column label="数量" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num">{{ qty(row.qty) }}</span>
                <span class="unit">{{ row.unit }}</span>
              </template>
            </el-table-column>
            <el-table-column label="单价" width="100" align="right">
              <template #default="{ row }">
                <span class="ct-num">{{ money(row.unit_price) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="金额" width="110" align="right">
              <template #default="{ row }">
                <span class="ct-num num-strong">{{ money(row.amount) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="remark" label="备注" min-width="100" />
          </el-table>

          <div class="items-foot">
            <span class="filter-grow" />
            <span>合计金额</span>
            <span class="amount ct-num">{{ money(detail.total_amount) }}</span>
          </div>

          <div v-if="detail.status === 'draft'" class="detail-actions">
            <el-button type="success" @click="detailVisible = false; doConfirm(detail)">确认单据</el-button>
            <el-button @click="detailVisible = false; openEdit(detail)">编辑</el-button>
          </div>
          <div v-else-if="detail.status === 'confirmed'" class="detail-actions">
            <el-button type="warning" plain @click="detailVisible = false; doRecall(detail)">撤销确认</el-button>
            <el-button type="danger" plain @click="detailVisible = false; doVoid(detail)">作废单据</el-button>
          </div>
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

.arrow {
  margin: 0 6px;
  color: var(--ct-text-4);
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 20px;
}

.form-grid .span-2 {
  grid-column: span 2;
}

.form-grid :deep(.el-select) {
  width: 100%;
}

.items-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 6px 0 8px;
}

.items-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--ct-text-1);
}

.items-note {
  font-size: 12px;
  color: var(--ct-text-4);
}

.items-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 4px 0;
  font-size: 13px;
  color: var(--ct-text-3);
}

.items-foot .amount {
  font-size: 16px;
  font-weight: 500;
  color: var(--ct-text-1);
}

.opt-main {
  display: block;
  line-height: 1.4;
}

.opt-sub {
  display: block;
  font-size: 11px;
  color: var(--ct-text-4);
  line-height: 1.2;
}

.unit {
  margin-left: 2px;
  font-size: 11px;
  color: var(--ct-text-4);
}

.detail-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.detail-no {
  font-size: 16px;
  font-weight: 500;
}

.detail-actions {
  display: flex;
  gap: 8px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 0.5px solid var(--ct-split);
}

/* ---- 图表采集填充 ---- */
.capture-upload {
  display: flex;
  align-items: center;
  gap: 12px;
}

.capture-file-input {
  display: none;
}

.capture-hint {
  font-size: 12px;
  color: var(--ct-text-4);
}

.capture-status {
  min-height: 60px;
  margin-top: 14px;
  font-size: 13px;
  color: var(--ct-text-3);
}

.capture-summary {
  margin: 14px 0 8px;
  font-size: 13px;
  color: var(--ct-text-2);
}

.capture-warning {
  margin-bottom: 8px;
}

.capture-code {
  display: block;
  font-size: 11px;
  color: var(--ct-text-4);
}

.capture-match {
  margin-top: 2px;
  font-size: 11px;
  color: var(--ct-success, #2e7d32);
}

.capture-match--low {
  color: #e6a23c;
}

.capture-raw {
  margin-top: 12px;
}

.capture-raw-text {
  max-height: 180px;
  overflow: auto;
  margin: 0;
  padding: 10px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ct-text-3);
  background: var(--ct-bg-2, rgba(0, 0, 0, 0.03));
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
