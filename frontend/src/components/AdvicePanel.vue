<script setup>
import { ref, watch, onMounted } from 'vue'
import { Lightbulb, Sparkles, RefreshCw, TriangleAlert, CircleCheck, Info } from 'lucide-vue-next'
import api from '../api'

const props = defineProps({
  scope: { type: String, default: 'all' },
  scopeId: { type: Number, default: null },
  title: { type: String, default: '教学意见' },
})

const data = ref(null)
const loading = ref(false)
const generating = ref(false)

const ICONS = { ok: CircleCheck, warn: TriangleAlert, danger: TriangleAlert, info: Info }

async function load(ai = false) {
  if (ai) generating.value = true
  else loading.value = true
  try {
    const { data: result } = await api.post('/analytics/advice',
      { scope: props.scope, id: props.scopeId, ai }, { timeout: 120000, silent: !ai })
    data.value = result
  } catch { /* 拦截器已提示 */ } finally { loading.value = false; generating.value = false }
}

onMounted(() => load())
watch(() => [props.scope, props.scopeId], () => load())
</script>

<template>
  <section class="panel">
    <div class="panel-head">
      <div>
        <h3><Lightbulb :size="16"/> {{ title }}</h3>
        <p>基于逐题得分率、错误类型与知识点掌握自动生成；AI 建议按需生成，不自动消耗额度。</p>
      </div>
      <div class="panel-tools">
        <el-button size="small" :loading="loading" @click="load(false)"><RefreshCw :size="14"/> 刷新</el-button>
        <el-button size="small" type="primary" :loading="generating" @click="load(true)"><Sparkles :size="14"/> 生成 AI 建议</el-button>
      </div>
    </div>
    <div v-if="loading && !data" class="empty-hint">正在分析批改数据…</div>
    <template v-else-if="data">
      <div class="insight-list">
        <div v-for="(tip, i) in data.insights" :key="i" class="insight" :class="tip.kind">
          <component :is="ICONS[tip.kind] || Info" :size="15"/>
          <span>{{ tip.text }}</span>
        </div>
      </div>
      <el-alert v-if="data.ai_error" class="mt-4" type="warning" :closable="false" :title="data.ai_error"/>
      <div v-if="data.ai_tip" class="ai-tip mt-4">
        <div class="row"><b style="font-size:13px;color:#0f766e">AI 教学建议</b><span class="chip teal">AI 生成 · 供参考</span></div>
        <p class="ai-tip-body">{{ data.ai_tip }}</p>
      </div>
    </template>
    <div v-else class="empty-hint">暂无分析数据。</div>
  </section>
</template>