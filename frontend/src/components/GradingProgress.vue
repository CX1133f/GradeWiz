<script setup>
import { computed } from 'vue'
import { gradingConfig } from '../stores/app'

const props = defineProps({
  detail: { type: Object, default: () => ({}) },
  status: { type: String, default: '' },
  maxScore: { type: Number, default: 100 },
})

const stages = computed(() => props.detail.stages || [])
const models = computed(() => props.detail.models || {})
const question = computed(() => props.detail.question)
const percent = computed(() => props.detail.percent ?? 0)
const running = computed(() => props.status === 'processing')

const lanes = computed(() => [1, 2, 3].map(n => {
  const role = `model${n}`
  const lane = models.value[role] || {}
  const configured = gradingConfig.value?.models?.find(m => m.role === role)
  let state = lane.status || 'pending'
  if (n === 3 && state === 'pending') {
    const arbitrate = stages.value.find(s => s.key === 'arbitrate')
    if (arbitrate?.detail?.skipped) state = 'skipped'
    else if (!stages.value.some(s => s.key === 'arbitrate')) state = 'idle'
  }
  return {
    role, n, label: n === 3 ? '模型 3 · 仲裁' : `模型 ${n} · 初评`,
    model: lane.model || configured?.model || '未配置', state,
    score: lane.score, items: lane.items, error: lane.error,
  }
}))

const STATE_TEXT = { pending: '等待中', idle: '待触发', running: '评分中', done: '已完成', failed: '失败', skipped: '无需仲裁' }
const headline = computed(() => {
  if (!running.value) return props.status === 'failed' ? '批阅失败' : '批阅完成'
  if (question.value?.question_no) return `正在批阅第 ${question.value.question_no} 题（${question.value.index}/${question.value.total}）`
  return props.detail.stage_label || '准备中'
})
</script>

<template>
  <div class="progress-card">
    <div class="progress-head">
      <span><i class="dot live" v-if="running" style="display:inline-block;margin-right:6px"></i>{{ headline }}</span>
      <span class="num">{{ percent }}%</span>
    </div>
    <el-progress :percentage="Math.min(100, percent)" :stroke-width="8" :show-text="false"
                 :status="status === 'failed' ? 'exception' : (running ? undefined : 'success')"/>
    <div v-if="stages.length" class="stepper">
      <span v-for="s in stages" :key="s.key" class="step" :class="s.status">
        <i class="step-dot"></i>{{ s.label }}
      </span>
    </div>
    <div class="lanes">
      <div v-for="lane in lanes" :key="lane.role" class="lane">
        <div class="lane-head"><span>{{ lane.label }}</span><span class="lane-state" :class="lane.state">{{ STATE_TEXT[lane.state] || lane.state }}</span></div>
        <div class="lane-model" :title="lane.model">{{ lane.model }}</div>
        <div v-if="lane.state === 'done'" class="lane-score">
          {{ lane.score == null ? '判定完成' : lane.score }}<small v-if="lane.items" class="muted"> · {{ lane.items }} 题</small>
        </div>
        <div v-else-if="lane.state === 'failed'" class="muted" style="color:var(--danger)">{{ (lane.error || '').slice(0, 60) }}</div>
        <div v-else class="muted">{{ lane.state === 'skipped' ? '模型 1/2 一致' : '—' }}</div>
      </div>
    </div>
  </div>
</template>