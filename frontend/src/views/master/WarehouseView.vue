<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { warehouseApi } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { useMetaStore } from '../../stores/meta'
import { dt } from '../../utils/format'

const auth = useAuthStore()
const meta = useMetaStore()

const loading = ref(false)
const rows = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filter = reactive({ keyword: '', status: null as number | null })

async function load() {
  loading.value = true
  try {
    const data = await warehouseApi.list({
      keyword: filter.keyword || undefined,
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
  Object.assign(filter, { keyword: '', status: null })
  search()
}

const dialogVisible = ref(false)
const submitting = ref(false)
const editingId = ref(0)
const form = reactive({
  code: '',
  name: '',
  type_code: 'center',
  location: '',
  manager: '',
  remark: '',
})

async function openCreate() {
  await meta.load()
  editingId.value = 0
  Object.assign(form, { code: '', name: '', type_code: 'center', location: '', manager: '', remark: '' })
  dialogVisible.value = true
}

function openEdit(row: any) {
  editingId.value = row.id
  Object.assign(form, {
    code: row.code,
    name: row.name,
    type_code: row.type_code,
    location: row.location || '',
    manager: row.manager || '',
    remark: row.remark || '',
  })
  dialogVisible.value = true
}

async function submit() {
  if (!form.name.trim()) return ElMessage.warning('请填写仓库名称')
  submitting.value = true
  try {
    const payload = {
      code: form.code || undefined,
      name: form.name.trim(),
      type_code: form.type_code,
      location: form.location,
      manager: form.manager,
      remark: form.remark,
    }
    if (editingId.value) {
      await warehouseApi.update(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await warehouseApi.create(payload)
      ElMessage.success('仓库已新增')
    }
    dialogVisible.value = false
    load()
  } finally {
    submitting.value = false
  }
}

async function toggleStatus(row: any) {
  const next = row.status === 1 ? 0 : 1
  await warehouseApi.setStatus(row.id, next)
  ElMessage.success(next === 1 ? '已启用' : '已停用，停用后不能开单')
  load()
}

async function remove(row: any) {
  try {
    await ElMessageBox.confirm(
      `删除仓库「${row.name}」为软删除：记录保留、只标记为停用，历史单据与库存仍可追溯，需要时可在列表里重新启用。`,
      '删除仓库',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await warehouseApi.remove(row.id)
  ElMessage.success('已删除（记录保留，状态置为停用）')
  load()
}

onMounted(async () => {
  await meta.load()
  load()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">仓库档案</h2>
        <p class="page-sub">仓库类型取自数据字典；停用后不能再作为单据的收发仓库</p>
      </div>
      <div v-if="auth.isAdmin" class="page-actions">
        <el-button type="primary" @click="openCreate">新增仓库</el-button>
      </div>
    </div>

    <div class="ct-card filter-bar">
      <el-input v-model="filter.keyword" placeholder="编码 / 名称 / 负责人" clearable @keyup.enter="search" @clear="search" />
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
        <el-table-column prop="name" label="仓库名称" min-width="150" />
        <el-table-column label="类型" width="110">
          <template #default="{ row }">{{ meta.label('warehouse_type', row.type_code) }}</template>
        </el-table-column>
        <el-table-column prop="location" label="位置" min-width="220" />
        <el-table-column prop="manager" label="负责人" width="100" />
        <el-table-column prop="remark" label="备注" min-width="140" />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <span class="ct-tag" :class="row.status === 1 ? 'ct-tag--success' : 'ct-tag--muted'">
              {{ row.status === 1 ? '启用' : '停用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="150">
          <template #default="{ row }"><span class="ct-num text-muted">{{ dt(row.created_at) }}</span></template>
        </el-table-column>
        <el-table-column v-if="auth.isAdmin" label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="primary" size="small" @click="toggleStatus(row)">
              {{ row.status === 1 ? '停用' : '启用' }}
            </el-button>
            <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>还没有仓库</template>
      </el-table>

      <div class="pager">
        <span class="pager-total">共 <b>{{ total }}</b> 个仓库</span>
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
      :title="editingId ? '编辑仓库' : '新增仓库'"
      width="560px"
      :close-on-click-modal="false"
    >
      <el-form label-width="90px" label-position="left">
        <el-form-item label="仓库编码">
          <el-input v-model="form.code" :placeholder="editingId ? '' : '留空自动生成（WH00x）'" :disabled="Boolean(editingId)" />
        </el-form-item>
        <el-form-item label="仓库名称" required>
          <el-input v-model="form.name" maxlength="64" placeholder="例如：中心材料库" />
        </el-form-item>
        <el-form-item label="仓库类型">
          <el-select v-model="form.type_code" style="width: 100%">
            <el-option v-for="t in meta.options('warehouse_type')" :key="t.value" :label="t.label" :value="t.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="位置">
          <el-input v-model="form.location" maxlength="128" placeholder="例如：广州市天河区仓库路 1 号" />
        </el-form-item>
        <el-form-item label="负责人">
          <el-input v-model="form.manager" maxlength="32" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" maxlength="255" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
