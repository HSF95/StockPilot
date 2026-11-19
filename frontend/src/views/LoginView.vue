<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const form = reactive({ username: 'admin', password: 'admin123' })
const loading = ref(false)
const error = ref('')

async function submit() {
  if (!form.username.trim() || !form.password) {
    error.value = '请输入账号和密码'
    return
  }
  loading.value = true
  error.value = ''
  try {
    await auth.login(form.username.trim(), form.password)
    const redirect = (route.query.redirect as string) || '/dashboard'
    router.replace(redirect)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败，请重试'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login">
    <section class="login-intro">
      <div class="intro-inner">
        <div class="brand">
          <div class="brand-mark">W</div>
          <span class="brand-name">材料仓库管理系统</span>
        </div>

        <h1 class="intro-title">材料从入场到消耗，<br />每一步都可追溯</h1>
        <p class="intro-desc">
          以材料为主体的库存账本：入库登记、项目领用、仓库间调拨、定期盘点，
          都由同一套库存引擎驱动，账实差异随时可查。
        </p>

        <ul class="intro-list">
          <li><span class="dot" />多仓库统一库存，按材料与仓库双向查看</li>
          <li><span class="dot" />单据确认才动账，草稿不留痕，作废自动冲正</li>
          <li><span class="dot" />全量流水可追溯，每一笔变动都带结存</li>
        </ul>
      </div>
      <div class="intro-foot">广州市道路研究院有限公司 · 内部系统</div>
    </section>

    <section class="login-form">
      <div class="form-inner">
        <h2>账号登录</h2>
        <p class="form-sub">请使用管理员分配的账号进入系统</p>

        <el-form label-position="top" @submit.prevent>
          <el-form-item label="账号">
            <el-input
              v-model="form.username"
              size="large"
              placeholder="请输入账号"
              autocomplete="username"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="form.password"
              type="password"
              size="large"
              placeholder="请输入密码"
              show-password
              autocomplete="current-password"
              @keyup.enter="submit"
            />
          </el-form-item>

          <div v-if="error" class="form-error">{{ error }}</div>

          <el-button type="primary" size="large" class="submit" :loading="loading" @click="submit">
            登 录
          </el-button>
        </el-form>

        <div class="form-hint">
          <span>演示账号</span>
          <code>admin / admin123</code>
          <span class="hint-sep">·</span>
          <span>普通账号</span>
          <code>clerk / user123</code>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login {
  height: 100%;
  display: flex;
  background: #fff;
}

.login-intro {
  width: 46%;
  min-width: 420px;
  padding: 56px 64px 32px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  color: #fff;
  background:
    radial-gradient(1200px 600px at -10% -20%, rgba(255, 255, 255, 0.18), transparent 60%),
    linear-gradient(150deg, #1b4fb8 0%, #2975f9 48%, #1756d4 100%);
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.16);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 15px;
  font-weight: 600;
}

.brand-name {
  font-size: 15px;
  letter-spacing: 0.4px;
}

.intro-title {
  margin: 40px 0 18px;
  font-size: 34px;
  line-height: 1.35;
  font-weight: 500;
  letter-spacing: 0.5px;
}

.intro-desc {
  margin: 0;
  max-width: 460px;
  font-size: 14px;
  line-height: 1.9;
  color: rgba(255, 255, 255, 0.78);
}

.intro-list {
  margin: 36px 0 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.intro-list li {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.86);
}

.dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.75);
  flex: none;
}

.intro-foot {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
  letter-spacing: 0.3px;
}

.login-form {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
}

.form-inner {
  width: 100%;
  max-width: 340px;
}

.form-inner h2 {
  margin: 0;
  font-size: 22px;
  font-weight: 500;
  color: var(--ct-text-1);
}

.form-sub {
  margin: 6px 0 28px;
  font-size: 13px;
  color: var(--ct-text-3);
}

.form-error {
  margin: -4px 0 14px;
  padding: 8px 10px;
  border-radius: var(--ct-radius-sm);
  background: var(--ct-danger-bg);
  color: var(--ct-danger);
  font-size: 13px;
}

.submit {
  width: 100%;
  margin-top: 6px;
  letter-spacing: 4px;
}

.form-hint {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 0.5px solid var(--ct-split);
  font-size: 12px;
  color: var(--ct-text-3);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.form-hint code {
  font-family: Consolas, "SF Mono", monospace;
  color: var(--ct-text-2);
  background: var(--ct-bg-page);
  padding: 1px 6px;
  border-radius: 3px;
}

.hint-sep {
  color: var(--ct-text-4);
}

@media (max-width: 900px) {
  .login-intro {
    display: none;
  }
}
</style>
