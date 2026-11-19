<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { dictApi } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { useMetaStore } from '../../stores/meta'

const auth = useAuthStore()
const meta = useMetaStore()

const types = ref<any[]>([])
const activeType = ref<string>('')
const items = ref<any[]>([])
const itemsLoading = ref(false)

async function loadTypes() {
  types.value = await dictApi.types()
  if (!activeType.value && types.value.length) activeType.value = types.value[0].type_code
  if (activeType.value) await loadItems()
}

async function loadItems() {
  if (!activeType.value) {
    items.value = []
    return
  }
  itemsLoading.value = true
  try {
    items.value = await dictApi.items({ type_code: activeType.value })
  } finally {
    itemsLoading.value = false
  }
}

function selectType(code: string) {
  activeType.value = code
  loadItems()
}

const activeTypeName = computed(() => types.value.find((t) => t.type_code === activeType.value)?.type_name || '')

// ---------------------------------------------------------------- 字典项表单

const itemDialog = ref(false)
const itemSubmitting = ref(false)
const editingItemId = ref(0)
const itemForm = reactive({ item_code: '', item_name: '', sort: 0, status: 1 })

function openItemCreate() {
  editingItemId.value = 0
  Object.assign(itemForm, { item_code: '', item_name: '', sort: items.value.length + 1, status: 1 })
  itemDialog.value = true
}

function openItemEdit(row: any) {
  editingItemId.value = row.id
  Object.assign(itemForm, {
    item_code: row.item_code,
    item_name: row.item_name,
    sort: row.sort,
    status: row.status,
  })
  itemDialog.value = true
}

async function submitItem() {
  if (!itemForm.item_code.trim()) return ElMessage.warning('请填写项编码')
  if (!itemForm.item_name.trim()) return ElMessage.warning('请填写项名称')
  itemSubmitting.value = true
  try {
    const payload = {
      type_code: activeType.value,
      item_code: itemForm.item_code.trim(),
      item_name: itemForm.item_name.trim(),
      sort: Number(itemForm.sort) || 0,
      status: itemForm.status,
    }
    if (editingItemId.value) {
      await dictApi.updateItem(editingItemId.value, payload)
      ElMessage.success('已保存')
    } else {
      await dictApi.createItem(payload)
      ElMessage.success('字典项已新增')
    }
    itemDialog.value = false
    await loadItems()
    meta.load(true).catch(() => {})
  } finally {
    itemSubmitting.value = false
  }
}

async function removeItem(row: any) {
  try {
    await ElMessageBox.confirm(`删除字典项「${row.item_name}」后，已引用该编码的历史数据不会自动改变。`, '删除字典项', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  await dictApi.deleteItem(row.id)
  ElMessage.success('已删除')
  await loadItems()
  meta.load(true).catch(() => {})
}

// ---------------------------------------------------------------- 字典类型表单

const typeDialog = ref(false)
const typeSubmitting = ref(false)
const editingTypeId = ref(0)
const typeForm = reactive({ type_code: '', type_name: '', remark: '', status: 1 })

function openTypeCreate() {
  editingTypeId.value = 0
  Object.assign(typeForm, { type_code: '', type_name: '', remark: '', status: 1 })
  typeDialog.value = true
}

function openTypeEdit(row: any) {
  editingTypeId.value = row.id
  Object.assign(typeForm, {
    type_code: row.type_code,
    type_name: row.type_name,
    remark: row.remark || '',
    status: row.status,
  })
  typeDialog.value = true
}

async function submitType() {
  if (!typeForm.type_code.trim()) return ElMessage.warning('请填写类型编码')
  if (!typeForm.type_name.trim()) return ElMessage.warning('请填写类型名称')
  typeSubmitting.value = true
  try {
    const payload = {
      type_code: typeForm.type_code.trim(),
      type_name: typeForm.type_name.trim(),
      remark: typeForm.remark,
      status: typeForm.status,
    }
    if (editingTypeId.value) {
      await dictApi.updateType(editingTypeId.value, payload)
      ElMessage.success('已保存')
    } else {
      await dictApi.createType(payload)
      ElMessage.success('字典类型已新增')
    }
    typeDialog.value = false
    await loadTypes()
    meta.load(true).catch(() => {})
  } finally {
    typeSubmitting.value = false
  }
}

async function removeType(row: any) {
  try {
    await ElMessageBox.confirm(`删除字典类型「${row.type_name}」前需先清空其下字典项。确定删除吗？`, '删除字典类型', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  await dictApi.deleteType(row.id)
  ElMessage.success('已删除')
  activeType.value = ''
  await loadTypes()
  meta.load(true).catch(() => {})
}

onMounted(loadTypes)
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">数据字典</h2>
        <p class="page-sub">
          材料类别、计量单位、单据类型等枚举值的唯一来源；编码被业务数据引用后不建议修改
        </p>
      </div>
      <div v-if="auth.isAdmin" class="page-actions">
        <el-button @click="openTypeCreate">新增类型</el-button>
        <el-button type="primary" :disabled="!activeType" @click="openItemCreate">新增字典项</el-button>
      </div>
    </div>

    <div class="dict-layout">
      <aside class="ct-card dict-types">
        <div class="dict-types-head">字典类型</div>
        <div
          v-for="type in types"
          :key="type.id"
          class="dict-type"
          :class="{ 'is-active': type.type_code === activeType }"
          @click="selectType(type.type_code)"
        >
          <div class="dict-type-name">{{ type.type_name }}</div>
          <div class="dict-type-code">{{ type.type_code }}</div>
          <el-button
            v-if="auth.isAdmin"
            class="dict-type-edit"
            link
            size="small"
            @click.stop="openTypeEdit(type)"
          >
            改
          </el-button>
          <el-button v-if="auth.isAdmin" class="dict-type-del" link type="danger" size="small" @click.stop="removeType(type)">
            删
          </el-button>
        </div>
      </aside>

      <section class="ct-card dict-items">
        <div class="dict-items-head">
          <span class="ct-card-title">{{ activeTypeName || '字典项' }}</span>
          <span class="text-muted">{{ activeType }}</span>
        </div>
        <el-table :data="items" size="small" v-loading="itemsLoading">
          <el-table-column prop="item_code" label="项编码" width="140" />
          <el-table-column prop="item_name" label="显示名称" min-width="160" />
          <el-table-column prop="sort" label="排序" width="80" align="right" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <span class="ct-tag" :class="row.status === 1 ? 'ct-tag--success' : 'ct-tag--muted'">
                {{ row.status === 1 ? '启用' : '停用' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column v-if="auth.isAdmin" label="操作" width="130" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openItemEdit(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="removeItem(row)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty>该类型下还没有字典项</template>
        </el-table>
      </section>
    </div>

    <el-dialog v-model="itemDialog" :title="editingItemId ? '编辑字典项' : '新增字典项'" width="480px">
      <el-form label-width="88px" label-position="left">
        <el-form-item label="所属类型">
          <span>{{ activeTypeName }}（{{ activeType }}）</span>
        </el-form-item>
        <el-form-item label="项编码" required>
          <el-input v-model="itemForm.item_code" maxlength="32" placeholder="例如 01、purchase，保存后不建议修改" />
        </el-form-item>
        <el-form-item label="显示名称" required>
          <el-input v-model="itemForm.item_name" maxlength="64" placeholder="例如 主材、采购入库" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="itemForm.sort" :min="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="itemForm.status" :active-value="1" :inactive-value="0" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="itemDialog = false">取消</el-button>
        <el-button type="primary" :loading="itemSubmitting" @click="submitItem">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="typeDialog" :title="editingTypeId ? '编辑字典类型' : '新增字典类型'" width="480px">
      <el-form label-width="88px" label-position="left">
        <el-form-item label="类型编码" required>
          <el-input
            v-model="typeForm.type_code"
            maxlength="32"
            :disabled="Boolean(editingTypeId)"
            placeholder="例如 material_category"
          />
        </el-form-item>
        <el-form-item label="类型名称" required>
          <el-input v-model="typeForm.type_name" maxlength="64" placeholder="例如 材料类别" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="typeForm.remark" maxlength="255" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="typeForm.status" :active-value="1" :inactive-value="0" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <div class="tip">类型编码是业务代码里的常量，创建后不允许修改。</div>
      <template #footer>
        <el-button @click="typeDialog = false">取消</el-button>
        <el-button type="primary" :loading="typeSubmitting" @click="submitType">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.dict-layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}

.dict-types {
  padding: 8px 0;
  overflow: hidden;
}

.dict-types-head {
  padding: 4px 16px 8px;
  font-size: 12px;
  color: var(--ct-text-4);
}

.dict-type {
  position: relative;
  padding: 8px 58px 8px 16px;
  cursor: pointer;
  border-left: 2px solid transparent;
}

.dict-type:hover {
  background: rgba(0, 0, 0, 0.02);
}

.dict-type.is-active {
  background: var(--ct-primary-light);
  border-left-color: var(--ct-primary);
}

.dict-type-name {
  font-size: 13px;
  color: var(--ct-text-1);
}

.dict-type.is-active .dict-type-name {
  color: var(--ct-primary);
  font-weight: 500;
}

.dict-type-code {
  font-size: 11px;
  color: var(--ct-text-4);
  font-family: Consolas, monospace;
}

.dict-type-edit,
.dict-type-del {
  position: absolute;
  top: 12px;
  opacity: 0;
}

.dict-type-edit {
  right: 34px;
}

.dict-type-del {
  right: 8px;
}

.dict-type:hover .dict-type-edit,
.dict-type:hover .dict-type-del {
  opacity: 1;
}

.dict-items {
  padding: 0 16px 12px;
}

.dict-items-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  height: 48px;
  align-items: center;
}

.dict-items-head .text-muted {
  font-size: 12px;
  font-family: Consolas, monospace;
}

.tip {
  padding: 8px 12px;
  border-radius: var(--ct-radius-sm);
  background: var(--ct-bg-page);
  color: var(--ct-text-3);
  font-size: 12px;
}
</style>
