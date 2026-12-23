<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, Eye, EyeOff, Maximize2 } from 'lucide-vue-next'
import api from '../api'
import { VERDICT_LABELS } from '../stores/app'

const props = defineProps({
  pages: { type: Array, default: () => [] },
  items: { type: Array, default: () => [] },
  activeNo: { type: String, default: '' },
  smart: { type: Boolean, default: false },
})
const emit = defineEmits(['select'])

const origin = api.defaults.baseURL.replace(/\/api\/v1$/, '')
const page = ref(1)
const zoom = ref(1)
const showMarks = ref(true)
const urls = ref({})
const pageErrors = ref({})
const loading = ref(false)
const stageRef = ref(null)

const marks = computed(() => props.items
  .filter(i => i.mark && i.mark.page === page.value)
  .map(i => ({
    no: String(i.question_no),
    mark: i.mark,
    verdict: i.teacher_verdict || i.verdict || 'unclear',
    score: i.teacher_score ?? i.suggested_score,
    max: i.max_score,
    anomaly: !!i.needs_manual,
  })))
const locatedCount = computed(() => props.items.filter(i => i.mark).length)

async function loadPage(target) {
  const info = props.pages.find(p => p.page === target)
  if (!info || urls.value[target]) return
  loading.value = true
  try {
    const { data } = await api.get(info.url, { baseURL: origin, responseType: 'blob', silent: true })
    urls.value = { ...urls.value, [target]: URL.createObjectURL(data) }
    if (pageErrors.value[target]) {
      const rest = { ...pageErrors.value }
      delete rest[target]
      pageErrors.value = rest
    }
  } catch { pageErrors.value = { ...pageErrors.value, [target]: '本页原卷图片加载失败' } } finally { loading.value = false }
}

watch(() => props.pages, (list, old) => {
  // 刷新时后端会返回新数组：内容一致则保留当前页码，避免用户被弹回第一页
  if (old && list.length === old.length && list.every((p, i) => p.url === old[i]?.url)) return
  page.value = 1
  if (list.length) loadPage(1)
}, { immediate: true })
watch(page, target => {
  loadPage(target)
  if (stageRef.value) stageRef.value.scrollTop = 0
})
watch(() => props.activeNo, no => {
  const item = props.items.find(i => String(i.question_no) === String(no))
  if (item?.mark && item.mark.page !== page.value) page.value = item.mark.page
})
onBeforeUnmount(() => Object.values(urls.value).forEach(URL.revokeObjectURL))

const symbol = verdict => ({ correct: '✓', partial: '◐', wrong: '✗', unclear: '?' })[verdict] || '?'
const badge = m => props.smart
  ? `${m.no} · ${VERDICT_LABELS[m.verdict]}`
  : `${m.no} · ${m.score == null ? '待评' : m.score}${m.max ? '/' + m.max : ''}`
function step(delta) {
  const next = page.value + delta
  if (next >= 1 && next <= props.pages.length) page.value = next
}
</script>

<template>
  <div>
    <div class="paper-toolbar">
      <el-button size="small" :disabled="page <= 1" aria-label="上一页" @click="step(-1)"><ChevronLeft :size="15"/></el-button>
      <span class="chip">第 {{ page }} / {{ pages.length || 1 }} 页</span>
      <el-button size="small" :disabled="page >= pages.length" aria-label="下一页" @click="step(1)"><ChevronRight :size="15"/></el-button>
      <el-button size="small" aria-label="缩小" @click="zoom = Math.max(0.6, zoom - 0.2)"><ZoomOut :size="15"/></el-button>
      <span class="chip num">{{ Math.round(zoom * 100) }}%</span>
      <el-button size="small" aria-label="放大" @click="zoom = Math.min(2.4, zoom + 0.2)"><ZoomIn :size="15"/></el-button>
      <el-button size="small" aria-label="适应宽度" @click="zoom = 1"><Maximize2 :size="15"/></el-button>
      <el-button size="small" @click="showMarks = !showMarks">
        <component :is="showMarks ? Eye : EyeOff" :size="15"/> {{ showMarks ? '隐藏痕迹' : '显示痕迹' }}
      </el-button>
      <span class="chip">{{ locatedCount }} / {{ items.length }} 题已定位</span>
    </div>
    <div class="paper-stage" ref="stageRef" v-loading="loading">
      <div v-if="urls[page]" class="paper-sheet" :style="{ width: (zoom * 100) + '%' }">
        <img :src="urls[page]" alt="学生答卷原卷"/>
        <template v-if="showMarks">
          <div v-for="m in marks" :key="m.no" class="mark" :class="[m.verdict, { active: String(activeNo) === m.no }]"
               :style="{ left: (m.mark.x * 100) + '%', top: (m.mark.y * 100) + '%', width: (m.mark.w * 100) + '%', height: (m.mark.h * 100) + '%' }"
               role="button" :tabindex="0" :aria-label="`第${m.no}题批阅痕迹`"
               @click="emit('select', m.no)" @keyup.enter="emit('select', m.no)">
            <span class="mark-badge"><span>{{ badge(m) }}</span></span>
            <span class="mark-symbol">{{ symbol(m.verdict) }}</span>
          </div>
        </template>
      </div>
      <div v-else class="paper-empty">
        <template v-if="pageErrors[page]">{{ pageErrors[page] }}，<el-button link type="primary" @click="loadPage(page)">重试</el-button></template>
        <template v-else>{{ pages.length ? '正在加载原卷页面…' : '该任务没有可显示的原卷文件' }}</template>
      </div>
    </div>
    <p class="muted mt-3">批阅痕迹由 AI 给出的作答区域坐标绘制；点击痕迹可定位到右侧题目。坐标为模型估计，复核时以原卷内容为准。</p>
  </div>
</template>