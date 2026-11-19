<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { codeRuleApi } from '../../api'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()

const loading = ref(false)
const rows = ref<any[]>([])
const previews = reactive<Record<string, string>>({})

async function load() {
  loading.value = true
  try {
    rows.value = await codeRuleApi.list()
    await Promise.all(
      rows.value.map(async (row) => {
        try {
          const data = await codeRuleApi.preview(row.biz_type)
          previews[row.biz_type] = data.preview
        } catch {
          previews[row.biz_type] = '—'
        }
      }),
    )
  } finally {
    loading.value = false
  }
}

const dialogVisible = ref(false)
const submitting = ref(false)
const editing = ref<any>(null)
const form = reactive({ prefix: '', date_format: 'yyyyMMdd', seq_length: 3 })

function openEdit(row: any) {
  editing.value = row
  Object.assign(form, {
    prefix: row.prefix,
    date_format: row.date_format,
    seq_length: row.seq_length,
  })
  dialogVisible.value = true
}

async function submit() {
  if (!form.prefix.trim()) return ElMessage.warning('请填写前缀')
  submitting.value = true
  try {
    await codeRuleApi.update(editing.value.id, {
      prefix: form.prefix.trim(),
      date_format: form.date_format,
      seq_length: Number(form.seq_length),
    })
    ElMessage.success('已保存，下一次生成单号即生效')
    dialogVisible.value = false
    load()
  } finally {
    submitting.value = false
  }
}

const DATE_LABEL: Record<string, string> = {
  none: '不含日期',
  yy: '两位年份',
  yyyyMMdd: '年月日',
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2 class="page-title">编码规则</h2>
        <p class="page-sub">
          单号 = 前缀 + 日期段 + 流水号；流水按「业务类型 + 日期段」独立计数，跨日期段自动归 1
        </p>
      </div>
    </div>

    <div class="ct-card table-card" v-loading="loading">
      <el-table :data="rows" size="small">
        <el-table-column prop="biz_name" label="业务类型" width="130" />
        <el-table-column prop="biz_type" label="类型编码" width="130">
          <template #default="{ row }">
            <span class="mono">{{ row.biz_type }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="prefix" label="前缀" width="100">
          <template #default="{ row }">
            <span class="mono">{{ row.prefix }}</span>
          </template>
        </el-table-column>
        <el-table-column label="日期段" width="120">
          <template #default="{ row }">{{ DATE_LABEL[row.date_format] || row.date_format }}</template>
        </el-table-column>
        <el-table-column label="流水位数" width="100" align="right">
          <template #default="{ row }">{{ row.seq_length }}</template>
        </el-table-column>
        <el-table-column label="当前序号" width="100" align="right">
          <template #default="{ row }"><span class="ct-num">{{ row.current_seq }}</span></template>
        </el-table-column>
        <el-table-column prop="seq_date" label="序号日期段" width="130" />
        <el-table-column label="下一个单号" min-width="180">
          <template #default="{ row }">
            <span class="mono preview">{{ previews[row.biz_type] || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="auth.isAdmin" label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="ct-card note">
      <div class="note-title">改规则前先确认</div>
      <ul>
        <li>改前缀只影响之后生成的单号，已生成的单号不会回溯修改。</li>
        <li>改日期段或流水位数会让「当前序号」的连续性中断，历史单号排序可能出现跳跃。</li>
        <li>预览不占用序号，可以放心点开看效果。</li>
      </ul>
    </div>

    <el-dialog v-model="dialogVisible" :title="`编辑编码规则 · ${editing?.biz_name || ''}`" width="480px">
      <el-form label-width="96px" label-position="left">
        <el-form-item label="前缀" required>
          <el-input v-model="form.prefix" maxlength="16" placeholder="例如 RK、CK、YK" />
        </el-form-item>
        <el-form-item label="日期段">
          <el-select v-model="form.date_format" style="width: 100%">
            <el-option label="不含日期" value="none" />
            <el-option label="两位年份（26）" value="yy" />
            <el-option label="年月日（20261119）" value="yyyyMMdd" />
          </el-select>
        </el-form-item>
        <el-form-item label="流水位数">
          <el-input-number v-model="form.seq_length" :min="1" :max="8" controls-position="right" />
          <span class="hint">位数为 3 时，第 1 号为 001</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.mono {
  font-family: Consolas, "SF Mono", monospace;
  font-size: 12px;
}

.preview {
  color: var(--ct-primary);
}

.note {
  padding: 14px 16px;
}

.note-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--ct-text-1);
  margin-bottom: 6px;
}

.note ul {
  margin: 0;
  padding-left: 18px;
  color: var(--ct-text-3);
  font-size: 12px;
  line-height: 1.9;
}

.hint {
  margin-left: 10px;
  font-size: 12px;
  color: var(--ct-text-4);
}
</style>
