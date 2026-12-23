<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Inbox, CircleCheck, ScanText, ChartNoAxesCombined, RefreshCw } from 'lucide-vue-next'
import api from '../api'
import StatCard from '../components/StatCard.vue'
import AnalysisView from '../components/AnalysisView.vue'
import AdvicePanel from '../components/AdvicePanel.vue'
import EmptyState from '../components/EmptyState.vue'
import { classes, assignments, exams, fmtRate } from '../stores/app'

const route = useRoute()
const router = useRouter()
const scope = ref(['assignment', 'exam', 'class'].includes(route.query.scope) ? route.query.scope : 'all')
const scopeId = ref(route.query.id ? Number(route.query.id) : null)
const overview = ref(null)
const analysis = ref(null)
const loading = ref(false)

const scopeOptions = computed(() => {
  if (scope.value === 'assignment') return assignments.value.map(a => ({ value: a.id, label: a.title }))
  if (scope.value === 'exam') return exams.value.map(e => ({ value: e.id, label: e.title }))
  if (scope.value === 'class') return classes.value.map(c => ({ value: c.id, label: c.name }))
  return []
})

async function loadOverview() {
  try {
    const { data } = await api.get('/analytics/overview', { silent: true })
    overview.value = data
  } catch { /* 拦截器已提示 */ }
}
async function loadAnalysis() {
  loading.value = true
  try {
    const params = { scope: scope.value }
    if (scope.value !== 'all' && scopeId.value) params.id = scopeId.value
    const { data } = await api.get('/analytics/analysis', { params, silent: true })
    analysis.value = data
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
onMounted(() => { loadOverview(); loadAnalysis() })
function syncUrl() {
  router.replace({ query: {
    scope: scope.value === 'all' ? undefined : scope.value,
    id: scope.value !== 'all' && scopeId.value ? scopeId.value : undefined,
  } })
}
watch(scope, () => { scopeId.value = null; syncUrl(); loadAnalysis() })
watch(scopeId, () => { if (scope.value === 'all' || scopeId.value) { syncUrl(); loadAnalysis() } })
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">学情分析</h1>
      <p class="page-desc">逐题平均分与得分率、知识点掌握雷达、错误类型分布与教师教学意见。</p>
    </div>
    <div class="page-head-actions">
      <el-select v-model="scope" class="select-xs" aria-label="分析范围">
        <el-option label="全部" value="all"/>
        <el-option label="按作业" value="assignment"/>
        <el-option label="按考试" value="exam"/>
        <el-option label="按班级" value="class"/>
      </el-select>
      <el-select v-if="scope !== 'all'" v-model="scopeId" filterable clearable placeholder="选择对象" class="select-sm" aria-label="分析对象">
        <el-option v-for="o in scopeOptions" :key="o.value" :label="o.label" :value="o.value"/>
      </el-select>
      <el-button :loading="loading" @click="loadOverview(); loadAnalysis()"><RefreshCw :size="15"/> 刷新</el-button>
    </div>
  </div>

  <div class="grid-4 mb-5">
    <StatCard label="导入答卷" :value="overview?.total_submissions ?? 0" foot="份" :icon="Inbox" tone="indigo"/>
    <StatCard label="已确认" :value="overview?.confirmed ?? 0" foot="份" :icon="CircleCheck" tone="green"/>
    <StatCard label="待复核" :value="overview?.awaiting_review ?? 0" foot="份" :icon="ScanText" tone="amber"/>
    <StatCard label="平均掌握率" :value="fmtRate(overview?.mastery)" :foot="`平均得分率 ${fmtRate(overview?.average_rate)}`" :icon="ChartNoAxesCombined" tone="teal"/>
  </div>

  <div v-loading="loading">
    <AnalysisView v-if="analysis" :analysis="analysis" :show-insights="false" :show-metrics="false"/>
    <EmptyState v-else-if="!loading" :icon="ChartNoAxesCombined" title="暂无分析数据"
                text="创建作业或考试、上传答卷并完成批阅后，这里会展示逐题平均分与知识点掌握。"/>
  </div>

  <AdvicePanel class="mt-5" :scope="scope" :scope-id="scopeId" title="教师教学意见"/>
</template>