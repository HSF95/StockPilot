<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { projectApi } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { money, qty } from '../../utils/format'

const auth = useAuthStore()

const loading = ref(false)
const rows = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filter = reactive({ keyword: '', status: null as number | null })

async function load() {
  loading.value = true
  try {
    const data = await projectApi.list({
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
  manager: '',
  start_date: null as string | null,
  end_date: null as string | null,
  remark: '',
})

function openCreate() {
  editingId.value = 0
  Object.assign(form, { code: '', name: '', manager: '', start_date: null, end_date: null, remark: '' })
  dialogVisible.value = true
}

function openEdit(row: any) {
  editingId.value = row.id
  Object.assign(form, {
    code: row.code,
    name: row.name,
    manager: row.manager || '',
    start_date: row.start_date,
    end_date: row.end_date,
    remark: row.remark || '',
  })
  dialogVisible.value = true
}

async function submit() {
  if (!form.name.trim()) return ElMessage.warning('请填写项目名称')
  if (form.start_date && form.end_date && form.start_date > form.end_date) {
    return ElMessage.warning('开工日期不能晚于竣工日期')
  }
  submitting.value = true
  try {
    const payload = {
      code: form.code || undefined,
      name: form.name.trim(),
      manager: form.manager,
      start_date: form.start_date || null,
      end_date: form.end_date || null,
      remark: form.remark,
    }
    if (editingId.value) {
      await projectApi.update(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await projectApi.create(payload)
      ElMessage.success('项目已新增')
    }
    dialogVisible.value = false
    load()
  } finally {
    submitting.value = false
  }
}

async function toggleStatus(row: any) {
  const next = row.status === 1 ? 0 : 1
  await projectApi.setStatus(row.id, next)
  ElMessage.success(next === 1 ? '已启用' : '已停用')
  load()
}

async function remove(row: any) {
  try {
    await ElMessageBox.confirm(
      `删除项目「${row.name}」为软删除：记录保留、只标记为停用，项目材料清单与领用记录一并保留，需要时可在列表里重新启用。`,
      '删除项目',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      },
    )
  } catch {
    return
  }
  await projectApi.remove(row.id)
  ElMessage.success('已删除（记录保留，状态置为停用）')
  load()
}

// ---------------------------------------------------------------- 用料

const usageVisible = ref(false)
const usageLoading = ref(false)
const usageProject = ref<any>(null)
const usageMaterials = ref<any[]>([])
const usageRecords = ref<any[]>([])

async function openUsage(row: any) {
  usageVisible.value = true
  usageLoading.value = true
  usageProject.value = row
  usageMaterials.value = []
  usageRecords.value = []
  try {
    const [materials, records] = await Promise.all([projectApi.materials(row.id), projectApi.usage(row.id)])
    usageMaterials.value = materials
    usageRecords.value = records
  } finally {
    usageLoading.value = false
  }
}

function progressColor(progress: number) {
  if (progress >= 100) return '#e21d1d'
  if (progress >= 80) return '#ed9600'
  return '#2975f9'
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">项目档案</h2>
        <p class="page-sub">项目领用出库时按项目归集材料成本，可查看计划用量与实际用量的偏差</p>
      </div>
      <div v-if="auth.isAdmin" class="page-actions">
        <el-button type="primary" @click="openCreate">新增项目</el-button>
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
        <el-table-column prop="code" label="编码" width="130" />
        <el-table-column prop="name" label="项目名称" min-width="200" />
        <el-table-column prop="manager" label="项目负责人" width="120" />
        <el-table-column prop="start_date" label="开工日期" width="120" />
        <el-table-column prop="end_date" label="竣工日期" width="120" />
        <el-table-column prop="remark" label="备注" min-width="160" />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <span class="ct-tag" :class="row.status === 1 ? 'ct-tag--success' : 'ct-tag--muted'">
              {{ row.status === 1 ? '启用' : '停用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openUsage(row)">用料分析</el-button>
            <template v-if="auth.isAdmin">
              <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
              <el-button link type="primary" size="small" @click="toggleStatus(row)">
                {{ row.status === 1 ? '停用' : '启用' }}
              </el-button>
              <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
            </template>
          </template>
        </el-table-column>
        <template #empty>还没有项目</template>
      </el-table>

      <div class="pager">
        <span class="pager-total">共 <b>{{ total }}</b> 个项目</span>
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
      :title="editingId ? '编辑项目' : '新增项目'"
      width="560px"
      :close-on-click-modal="false"
    >
      <el-form label-width="96px" label-position="left">
        <el-form-item label="项目编码">
          <el-input v-model="form.code" :placeholder="editingId ? '' : '留空自动生成（XM00x）'" :disabled="Boolean(editingId)" />
        </el-form-item>
        <el-form-item label="项目名称" required>
          <el-input v-model="form.name" maxlength="100" placeholder="例如：一号线土建三标" />
        </el-form-item>
        <el-form-item label="项目负责人">
          <el-input v-model="form.manager" maxlength="32" />
        </el-form-item>
        <el-form-item label="开工日期">
          <el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="竣工日期">
          <el-date-picker v-model="form.end_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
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

    <el-drawer v-model="usageVisible" :title="`用料分析 · ${usageProject?.name || ''}`" size="760px">
      <div v-loading="usageLoading">
        <div class="section-title">材料清单与用量进度</div>
        <el-table :data="usageMaterials" size="small" :show-overflow-tooltip="true">
          <el-table-column prop="material_code" label="编码" width="110" />
          <el-table-column prop="material_name" label="材料" min-width="130" />
          <el-table-column prop="spec" label="规格" min-width="130" />
          <el-table-column label="计划" width="90" align="right">
            <template #default="{ row }"><span class="ct-num">{{ qty(row.plan_qty) }}</span></template>
          </el-table-column>
          <el-table-column label="已用" width="90" align="right">
            <template #default="{ row }"><span class="ct-num">{{ qty(row.used_qty) }}</span></template>
          </el-table-column>
          <el-table-column label="剩余" width="90" align="right">
            <template #default="{ row }"><span class="ct-num">{{ qty(row.remain_qty) }}</span></template>
          </el-table-column>
          <el-table-column label="进度" min-width="130">
            <template #default="{ row }">
              <el-progress
                :percentage="Math.min(Number(row.progress || 0), 100)"
                :stroke-width="6"
                :color="progressColor(Number(row.progress || 0))"
                :format="() => `${Number(row.progress || 0).toFixed(0)}%`"
              />
            </template>
          </el-table-column>
          <template #empty>该项目还没有维护材料计划用量</template>
        </el-table>

        <div class="section-title">领用记录</div>
        <el-table :data="usageRecords" size="small" max-height="300">
          <el-table-column prop="order_no" label="出库单号" width="164" />
          <el-table-column prop="material_name" label="材料" min-width="140" />
          <el-table-column label="数量" width="100" align="right">
            <template #default="{ row }"><span class="ct-num">{{ qty(row.qty) }}</span></template>
          </el-table-column>
          <el-table-column label="金额" width="120" align="right">
            <template #default="{ row }"><span class="ct-num">{{ money(row.amount) }}</span></template>
          </el-table-column>
          <el-table-column label="确认时间" width="150">
            <template #default="{ row }"><span class="ct-num text-muted">{{ row.confirmed_at || '—' }}</span></template>
          </el-table-column>
          <template #empty>暂无领用记录</template>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.section-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--ct-text-1);
  margin: 4px 0 10px;
}

.section-title:not(:first-child) {
  margin-top: 22px;
}
</style>
