<script setup>
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { RefreshCw, LogOut } from 'lucide-vue-next'
import SidebarNav from './components/SidebarNav.vue'
import LoginPage from './pages/LoginPage.vue'
import { token, teacherName, teacherInitial, pageLoading, health, loadAll, logout, checkHealth, syncBatchStatus } from './stores/app'

const route = useRoute()
const pageTitle = computed(() => route.meta.title || '工作台')
const crumbParents = computed(() => (route.meta.parents || []).map(p => ({
  title: p.title,
  path: p.path.replace(/:(\w+)/g, (_, key) => route.params[key]),
})))

async function bootstrap() {
  checkHealth()
  try { await loadAll() } catch { /* 拦截器已提示 */ }
  syncBatchStatus()
}

onMounted(() => { if (token.value) bootstrap() })
watch(token, t => { if (t) bootstrap() })
</script>

<template>
  <LoginPage v-if="!token"/>
  <div v-else class="app-shell">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <aside class="sidebar">
      <div class="brand">
        <img src="/logo.png" class="brand-logo" alt="GradeWiz 智阅 AI"/>
        <div><b>GradeWiz</b><small>智阅 AI · WORKSPACE</small></div>
      </div>
      <SidebarNav/>
      <div class="sidebar-foot">
        <div class="avatar" aria-hidden="true">{{ teacherInitial }}</div>
        <div class="teacher-info"><b>{{ teacherName }}</b><small>教师工作空间</small></div>
        <button class="icon-btn" title="退出登录" aria-label="退出登录" @click="logout"><LogOut :size="17"/></button>
      </div>
    </aside>
    <div class="main-area">
      <header class="topbar">
        <nav class="crumb" aria-label="面包屑">
          <RouterLink to="/dashboard">GradeWiz</RouterLink>
          <template v-for="p in crumbParents" :key="p.path">
            <span class="crumb-sep">/</span><RouterLink :to="p.path">{{ p.title }}</RouterLink>
          </template>
          <span class="crumb-sep">/</span><span class="crumb-current">{{ pageTitle }}</span>
        </nav>
        <div class="top-actions">
          <span class="health-chip" :class="health === false ? 'down' : health === null ? 'checking' : ''"
                role="status" aria-live="polite">
            <i class="health-dot" aria-hidden="true"></i>
            <span>{{ health === false ? '服务未连接' : health === null ? '检查服务中' : '服务正常' }}</span>
          </span>
          <el-button circle :loading="pageLoading" aria-label="刷新数据" @click="loadAll"><RefreshCw :size="16"/></el-button>
          <div class="avatar teal" aria-hidden="true">{{ teacherInitial }}</div>
        </div>
      </header>
      <main id="main-content" class="content" :aria-busy="pageLoading">
        <RouterView/>
      </main>
    </div>
  </div>
</template>