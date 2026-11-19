<script setup lang="ts">
import { onMounted, ref } from 'vue'
import axios from 'axios'

const status = ref<'checking' | 'ok' | 'fail'>('checking')
const detail = ref('')

onMounted(async () => {
  try {
    const { data } = await axios.get('/api/health')
    status.value = data.status === 'ok' ? 'ok' : 'fail'
    detail.value = `数据库 ${data.database}，连接测试值 ${data.roundtrip}`
  } catch (e) {
    status.value = 'fail'
    detail.value = e instanceof Error ? e.message : String(e)
  }
})
</script>

<template>
  <div style="max-width: 640px; margin: 80px auto; padding: 0 24px">
    <h2 style="font-weight: 600; letter-spacing: 1px">材料仓库管理系统</h2>
    <p style="color: #888; margin-top: 4px">环境自检页面，用于确认前后端与数据库三段链路是否打通。</p>

    <el-card shadow="never" style="margin-top: 24px">
      <div style="display: flex; align-items: center; gap: 12px">
        <el-tag v-if="status === 'checking'" type="info">检测中</el-tag>
        <el-tag v-else-if="status === 'ok'" type="success">链路正常</el-tag>
        <el-tag v-else type="danger">连接失败</el-tag>
        <span style="color: #666; font-size: 14px">{{ detail }}</span>
      </div>
    </el-card>
  </div>
</template>
