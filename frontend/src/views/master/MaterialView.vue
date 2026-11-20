<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { materialApi } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { useMetaStore } from '../../stores/meta'
import { money, qty } from '../../utils/format'

const auth = useAuthStore()
const meta = useMetaStore()

const loading = ref(false)
const rows = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filter = reactive({ keyword: '', category_code: '', status: null as number | null })

async function load() {
  loading.value = true
  try {
    const data = await materialApi.list({
      keyword: filter.keyword || undefined,
      category_code: filter.category_code || undefined,
      status: filter.status === null ? undefined : filter.status,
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
  Object.assign(filter, { keyword: '', category_code: '', status: null })
  search()
}

// ---------------------------------------------------------------- 表单

const dialogVisible = ref(false)
const submitting = ref(false)
const editingId = ref(0)
const codeHint = ref('')
const form = reactive({
  code: '',
  name: '',
  spec: '',
  unit: 't',
  category_code: '01',
  safety_stock: 0,
  ref_price: 0,
  remark: '',
})

async function openCreate() {
  await meta.load()
  editingId.value = 0
  Object.assign(form, {
    code: '',
    name: '',
    spec: '',
    unit: meta.options('unit')[0]?.value || 't',
    category_code: meta.options('material_category')[0]?.value || '01',
    safety_stock: 0,
    ref_price: 0,
    remark: '',
  })
  dialogVisible.value = true
  refreshCodeHint()
}

async function refreshCodeHint() {
  if (editingId.value) return
  try {
    const data = await materialApi.nextCode(form.category_code)
    codeHint.value = data.code
    form.code = ''
  } catch {
    codeHint.value = ''
  }
}

function openEdit(row: any) {
  editingId.value = row.id
  Object.assign(form, {
    code: row.code,
    name: row.name,
    spec: row.spec,
    unit: row.unit,
    category_code: row.category_code,
    safety_stock: Number(row.safety_stock),
    ref_price: Number(row.ref_price),
    remark: row.remark || '',
  })
  dialogVisible.value = true
}

async function submit() {
  if (!form.name.trim()) return ElMessage.warning('请填写材料名称')
  if (!form.unit) return ElMessage.warning('请选择计量单位')
  if (!form.category_code) return ElMessage.warning('请选择材料类别')

  submitting.value = true
  try {
    const payload = {
      code: form.code || undefined,
      name: form.name.trim(),
      spec: form.spec.trim(),
      unit: form.unit,
      category_code: form.category_code,
      safety_stock: Number(form.safety_stock) || 0,
      ref_price: Number(form.ref_price) || 0,
      remark: form.remark || '',
    }
    if (editingId.value) {
      await materialApi.update(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await materialApi.create(payload)
      ElMessage.success('材料已新增')
    }
    dialogVisible.value = false
    load()
  } finally {
    submitting.value = false
  }
}

async function toggleStatus(row: any) {
  const next = row.status === 1 ? 0 : 1
  await materialApi.setStatus(row.id, next)
  ElMessage.success(next === 1 ? '已启用' : '已停用，停用后不能开单')
  load()
}

async function remove(row: any) {
  try {
    await ElMessageBox.confirm(
      `删除材料「${row.name} ${row.spec}」为软删除：记录保留、只标记为停用，历史单据与库存流水仍可追溯，需要时可在列表里重新启用。`,
      '删除材料',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await materialApi.remove(row.id)
  ElMessage.success('已删除（记录保留，状态置为停用）')
  load()
}

const unitLabel = (unit: string) => meta.label('unit', unit)

onMounted(async () => {
  await meta.load()
  load()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">材料档案</h2>
        <p class="page-sub">
          材料编码规则：CL + 类别序号（两位）+ 四位流水；类别与单位取自数据字典
        </p>
      </div>
      <div v-if="auth.isAdmin" class="page-actions">
        <el-button type="primary" @click="openCreate">新增材料</el-button>
      </div>
    </div>

    <div class="ct-card filter-bar">
      <el-input v-model="filter.keyword" placeholder="编码 / 名称 / 规格" clearable @keyup.enter="search" @clear="search" />
      <el-select v-model="filter.category_code" placeholder="全部类别" clearable @change="search">
        <el-option v-for="c in meta.options('material_category')" :key="c.value" :label="c.label" :value="c.value" />
      </el-select>
      <el-select v-model="filter.status" placeholder="全部状态" clearable @change="search">
        <el-option label="启用" :value="1" />
        <el-option label="停用" :value="0" />
      </el-select>
      <span class="filter-grow" />
      <el-button @click="reset">重置</el-button>
      <el-button type="primary" @click="search">查询</el-button>
    </div>

    <div class="table-card" v-loading="loading">
      <el-table :data="rows" size="small" :show-overflow-tooltip="true">
        <el-table-column prop="code" label="编码" width="120" />
        <el-table-column prop="name" label="材料名称" min-width="150" />
        <el-table-column prop="spec" label="规格" min-width="170" />
        <el-table-column label="单位" width="80">
          <template #default="{ row }">{{ unitLabel(row.unit) }}</template>
        </el-table-column>
        <el-table-column label="类别" width="100">
          <template #default="{ row }">{{ meta.label('material_category', row.category_code) }}</template>
        </el-table-column>
        <el-table-column label="安全库存" width="110" align="right">
          <template #default="{ row }">
            <span class="ct-num text-muted">{{ row.safety_stock ? qty(row.safety_stock) : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="参考单价" width="110" align="right">
          <template #default="{ row }">
            <span class="ct-num">{{ money(row.ref_price) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <span class="ct-tag" :class="row.status === 1 ? 'ct-tag--success' : 'ct-tag--muted'">
              {{ row.status === 1 ? '启用' : '停用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="140" />
        <el-table-column v-if="auth.isAdmin" label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="primary" size="small" @click="toggleStatus(row)">
              {{ row.status === 1 ? '停用' : '启用' }}
            </el-button>
            <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>还没有材料，先新增材料才能开单</template>
      </el-table>

      <div class="pager">
        <span class="pager-total">共 <b>{{ total }}</b> 种材料</span>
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

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑材料' : '新增材料'"
      width="640px"
      :close-on-click-modal="false"
    >
      <el-form label-width="90px" label-position="left">
        <div class="form-grid">
          <el-form-item label="材料编码">
            <el-input v-model="form.code" :placeholder="editingId ? '' : `留空自动生成（${codeHint}）`" :disabled="Boolean(editingId)" />
          </el-form-item>
          <el-form-item label="材料类别" required>
            <el-select v-model="form.category_code" style="width: 100%" :disabled="Boolean(editingId)" @change="refreshCodeHint">
              <el-option v-for="c in meta.options('material_category')" :key="c.value" :label="c.label" :value="c.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="材料名称" required>
            <el-input v-model="form.name" maxlength="100" placeholder="例如：螺纹钢筋" />
          </el-form-item>
          <el-form-item label="规格型号">
            <el-input v-model="form.spec" maxlength="100" placeholder="例如：HRB400 φ12" />
          </el-form-item>
          <el-form-item label="计量单位" required>
            <el-select v-model="form.unit" style="width: 100%">
              <el-option v-for="u in meta.options('unit')" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="参考单价">
            <el-input-number v-model="form.ref_price" :min="0" :precision="2" :step="1" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="安全库存">
            <el-input-number v-model="form.safety_stock" :min="0" :precision="2" :step="1" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="form.remark" maxlength="255" placeholder="可不填" />
          </el-form-item>
        </div>
      </el-form>
      <div class="tip">安全库存为 0 表示不参与预警；参考单价用于库存金额估算，不影响已确认单据的金额。</div>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 18px;
}

.tip {
  padding: 8px 12px;
  border-radius: var(--ct-radius-sm);
  background: var(--ct-bg-page);
  color: var(--ct-text-3);
  font-size: 12px;
  line-height: 1.7;
}
</style>
