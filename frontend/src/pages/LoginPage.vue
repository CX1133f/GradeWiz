<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { login } from '../stores/app'

const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  if (!email.value.trim() || !password.value) { error.value = '请输入邮箱与密码'; return }
  loading.value = true
  error.value = ''
  try {
    await login(email.value.trim(), password.value)
    ElMessage.success('登录成功')
  } catch (e) { error.value = e.friendlyMessage || '登录失败' } finally { loading.value = false }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-shell">
      <aside class="auth-aside" aria-label="产品介绍">
        <div class="brand">
          <img src="/logo.png" class="brand-logo" alt="GradeWiz 智阅 AI"/>
          <div><b>GradeWiz</b><small>智阅 AI</small></div>
        </div>
        <div>
          <h2>Smarter Grading.<br/>Better Teaching.</h2>
          <p>智能批阅系统：作业批改、试卷批改与智能批阅三种方式，三模型共识评分，逐题知识点分析与教学意见。</p>
        </div>
        <div class="auth-features">
          <div class="auth-feature"><span class="check">✓</span>批量上传答卷，原卷留痕逐题复核</div>
          <div class="auth-feature"><span class="check">✓</span>三模型并行评分 + 分歧仲裁</div>
          <div class="auth-feature"><span class="check">✓</span>智能批阅无需答案，AI 自解判对错</div>
          <div class="auth-feature"><span class="check">✓</span>知识点雷达与教师教学意见</div>
        </div>
      </aside>
      <section class="auth-card">
        <h1>欢迎回来</h1>
        <p class="muted">登录后继续管理班级与批阅任务。</p>
        <el-form @submit.prevent="submit">
          <el-form-item><el-input v-model="email" placeholder="教师邮箱" size="large" aria-label="教师邮箱"/></el-form-item>
          <el-form-item><el-input v-model="password" type="password" show-password placeholder="密码" size="large" aria-label="密码"/></el-form-item>
          <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/>
          <el-button type="primary" size="large" class="full mt-5" native-type="submit" :loading="loading">登录工作台</el-button>
        </el-form>
        <p class="auth-footnote">AI 结果为评分建议，需教师核对原卷后确认。请勿上传未经授权的学生个人信息。</p>
      </section>
    </div>
  </div>
</template>