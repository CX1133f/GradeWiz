<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Sparkles, Plus, Trash2, CircleCheck, Crosshair, TriangleAlert, Move, ChevronLeft, ChevronRight, ZoomIn, ZoomOut, Maximize2 } from 'lucide-vue-next'
import api from '../api'
import { assignments } from '../stores/app'

const props = defineProps({
  assignmentId: { type: Number, required: true },
  editorMode: { type: String, default: 'region' },   // region=切块（只留框+共用准则）；list=题目清单
  totalScore: { type: Number, default: 100 },
  files: { type: Array, default: () => [] },
})
const emit = defineEmits(['saved'])

const questions = ref([])
const sampleId = ref(null)
const pages = ref([])
const page = ref(1)
const zoom = ref(1)
const pageUrls = ref({})
const activeIndex = ref(-1)
const drawing = ref(null)
const canvasRef = ref(null)
const extracting = ref(false)
const saving = ref(false)
const loading = ref(false)
const sharedCriteria = ref('')

const regionMode = computed(() => props.editorMode === 'region')
const scoreSum = computed(() => Math.round(questions.value.reduce((s, q) => s + (Number(q.max_score) || 0), 0) * 100) / 100)
const currentUrl = computed(() => pageUrls.value[`${sampleId.value}-${page.value}`] || '')
const pageQuestions = computed(() => questions.value.map((q, i) => ({ q, i })).filter(x => x.q.page_index === page.value && x.q.w > 0))
const locatedCount = computed(() => questions.value.filter(q => q.page_index >= 1 && q.w > 0).length)
function stepPage(delta) {
  const next = page.value + delta
  if (next >= 1 && next <= pages.value.length) page.value = next
}

async function load() {
  if (!props.assignmentId) return
  loading.value = true
  try {
    const { data } = await api.get(`/assignments/${props.assignmentId}/questions`, { silent: true })
    questions.value = (data.questions || []).map(q => ({ ...q }))
    sharedCriteria.value = assignments.value.find(a => a.id === props.assignmentId)?.grading_criteria || ''
    sampleId.value = data.sample?.file_id || null
    pages.value = []
    if (sampleId.value) await loadPages()
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}

async function loadPages() {
  if (!sampleId.value) { pages.value = []; return }
  try {
    const { data } = await api.get(`/assignments/${props.assignmentId}/files/${sampleId.value}/pages`, { silent: true })
    pages.value = data.pages
    if (page.value > pages.value.length) page.value = 1
    await ensureImage()
  } catch { pages.value = [] }
}

async function ensureImage() {
  const key = `${sampleId.value}-${page.value}`
  if (!sampleId.value || pageUrls.value[key]) return
  try {
    const { data } = await api.get(`/assignments/${props.assignmentId}/files/${sampleId.value}/pages/${page.value}`,
      { responseType: 'blob', silent: true })
    pageUrls.value = { ...pageUrls.value, [key]: URL.createObjectURL(data) }
  } catch { /* 拦截器已提示 */ }
}

onMounted(load)
watch(() => props.assignmentId, load)
watch(sampleId, () => { page.value = 1; loadPages() })
watch(page, ensureImage)
onBeforeUnmount(() => {
  Object.values(pageUrls.value).forEach(URL.revokeObjectURL)
  window.removeEventListener('mousemove', onMove)
  window.removeEventListener('mouseup', onUp)
})

function norm(e) {
  const rect = canvasRef.value.getBoundingClientRect()
  return {
    x: Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)),
    y: Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height)),
  }
}
function clampBox(b) {
  const x = Math.min(Math.max(b.x, 0), 1), y = Math.min(Math.max(b.y, 0), 1)
  return { x, y, w: Math.max(0, Math.min(b.w, 1 - x)), h: Math.max(0, Math.min(b.h, 1 - y)) }
}

// 统一指针交互：空白拖框新建；框上按下移动整框；右下角手柄缩放
const drag = ref(null)   // {mode:'draw'|'move'|'resize', index, origin, anchor}
function onDown(e) {
  if (e.button !== 0 || !canvasRef.value) return
  const p = norm(e)
  drag.value = { mode: 'draw', origin: p, index: -1 }
  drawing.value = { x: p.x, y: p.y, w: 0, h: 0 }
  activeIndex.value = -1
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}
function startMove(e, i) {
  if (e.button !== 0) return
  e.stopPropagation()
  const q = questions.value[i]
  drag.value = { mode: 'move', origin: norm(e), anchor: { x: q.x, y: q.y } }
  activeIndex.value = i
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}
function startResize(e, i) {
  if (e.button !== 0) return
  e.stopPropagation()
  const q = questions.value[i]
  drag.value = { mode: 'resize', index: i, anchor: { x: q.x, y: q.y, w: q.w, h: q.h } }
  activeIndex.value = i
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}
function onMove(e) {
  const d = drag.value
  if (!d) return
  const p = norm(e)
  if (d.mode === 'draw') {
    drawing.value = { x: Math.min(p.x, d.origin.x), y: Math.min(p.y, d.origin.y), w: Math.abs(p.x - d.origin.x), h: Math.abs(p.y - d.origin.y) }
  } else if (d.mode === 'move') {
    const q = questions.value[activeIndex.value]
    if (!q) return
    q.x = Math.min(Math.max(d.anchor.x + (p.x - d.origin.x), 0), 1 - q.w)
    q.y = Math.min(Math.max(d.anchor.y + (p.y - d.origin.y), 0), 1 - q.h)
  } else if (d.mode === 'resize') {
    const q = questions.value[d.index]
    if (!q) return
    q.w = Math.max(0.01, Math.min(p.x - q.x, 1 - q.x))
    q.h = Math.max(0.01, Math.min(p.y - q.y, 1 - q.h))
  }
}
function onUp() {
  window.removeEventListener('mousemove', onMove)
  window.removeEventListener('mouseup', onUp)
  const d = drag.value
  drag.value = null
  if (!d || d.mode !== 'draw') { drawing.value = null; return }
  const r = drawing.value
  drawing.value = null
  if (!r || r.w < 0.015 || r.h < 0.015) return
  questions.value.push({
    question_no: nextNo(), stem: '', question_type: 'objective', max_score: 0,
    knowledge_point: '', reference_answer: '', grading_note: '',
    page_index: page.value, ...clampBox(r),
  })
  activeIndex.value = questions.value.length - 1
}
function nextNo() {
  const used = new Set(questions.value.map(q => String(q.question_no)))
  let n = 1
  while (used.has(String(n))) n++
  return String(n)
}
function addManual() {
  questions.value.push({
    question_no: nextNo(), stem: '', question_type: 'objective', max_score: 0,
    knowledge_point: '', reference_answer: '', grading_note: '', page_index: page.value || 1,
    x: 0.08, y: 0.08, w: 0.4, h: 0.12,
  })
  activeIndex.value = questions.value.length - 1
}
function removeAt(i) {
  questions.value.splice(i, 1)
  if (activeIndex.value === i) activeIndex.value = -1
  else if (activeIndex.value > i) activeIndex.value -= 1
}
function focusRow(i) {
  activeIndex.value = i
  const q = questions.value[i]
  if (q.page_index >= 1 && q.page_index !== page.value) page.value = q.page_index
}
function onKeydown(e) {
  if (!regionMode.value) return
  const tag = (e.target?.tagName || '').toLowerCase()
  if (tag === 'input' || tag === 'textarea' || tag === 'select') return
  if ((e.key === 'Delete' || e.key === 'Backspace') && activeIndex.value >= 0) {
    e.preventDefault(); removeAt(activeIndex.value)
  } else if (e.key === 'Escape') {
    activeIndex.value = -1
  }
}
onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))

// 启发式不匹配提示（几何规则，零额度）：重叠 / 过小 / 过高 / 未定位
function overlap(a, b) {
  const ix = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x))
  const iy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y))
  const inter = ix * iy
  const smaller = Math.min(a.w * a.h, b.w * b.h) || 1e-9
  return inter / smaller
}
const boxIssues = computed(() => questions.value.map((q, i) => {
  const issues = []
  if (!(q.page_index >= 1 && q.w > 0 && q.h > 0)) { issues.push('未定位'); return issues }
  if (q.w < 0.05 || q.h < 0.025) issues.push('框过小，可能没框住整题')
  if (q.h > 0.5) issues.push('框过高，可能跨了多题')
  for (let j = 0; j < questions.value.length; j++) {
    if (j === i) continue
    const o = questions.value[j]
    if (o.page_index === q.page_index && overlap(q, o) > 0.25) { issues.push(`与第 ${o.question_no} 题框重叠`); break }
  }
  return issues
}))
const issueCount = computed(() => boxIssues.value.filter(x => x.length).length)

async function extract() {
  if (!sampleId.value) { ElMessage.warning('请先上传一份答卷作为样卷'); return }
  if (questions.value.length) {
    try { await ElMessageBox.confirm('AI 提取会覆盖当前切块，确定继续？', 'AI 提取题目', { type: 'warning', confirmButtonText: '覆盖并提取', cancelButtonText: '取消' }) }
    catch { return }
  }
  extracting.value = true
  try {
    const { data } = await api.post(`/assignments/${props.assignmentId}/questions/extract`,
      { file_id: sampleId.value }, { timeout: 300000 })
    questions.value = data.questions.map(q => ({ ...q }))
    activeIndex.value = -1
    ElMessage.success(data.message)
  } catch { /* 拦截器已提示 */ } finally { extracting.value = false }
}

async function save() {
  if (!questions.value.length) { ElMessage.warning(regionMode.value ? '请先框定题目区域，或用 AI 提取题目' : '请先添加题目，或用 AI 提取题目'); return }
  if (questions.value.some(q => !String(q.question_no).trim())) { ElMessage.warning('每道题都要填写题号'); return }
  if (regionMode.value) {
    if (questions.value.some(q => !(q.page_index >= 1 && q.w > 0 && q.h > 0))) {
      ElMessage.warning('切块批改需要每个框都在样卷上定位到题目区域'); return
    }
    if (!sharedCriteria.value.trim() && questions.value.every(q => !String(q.reference_answer || '').trim())) {
      try { await ElMessageBox.confirm('尚未填写「共用参考答案 / 评分准则」，切块批阅将无参考可比对、全部转人工。仍要保存吗？', '缺少共用准则', { type: 'warning', confirmButtonText: '仍要保存', cancelButtonText: '去填写' }) }
      catch { return }
    }
  }
  saving.value = true
  try {
    if (regionMode.value) {
      await api.put(`/assignments/${props.assignmentId}`, { grading_criteria: sharedCriteria.value })
    }
    const payload = {
      questions: questions.value.map(q => ({
        question_no: String(q.question_no).trim(), stem: q.stem || '', question_type: q.question_type || 'objective',
        max_score: Number(q.max_score) || 0, knowledge_point: q.knowledge_point || '',
        reference_answer: q.reference_answer || '', grading_note: q.grading_note || '',
        page_index: Number(q.page_index) || 0, x: Number(q.x) || 0, y: Number(q.y) || 0,
        w: Number(q.w) || 0, h: Number(q.h) || 0,
      })),
      grading_mode: regionMode.value ? 'region' : undefined,
    }
    const { data } = await api.put(`/assignments/${props.assignmentId}/questions`, payload)
    ElMessage.success(data.message)
    emit('saved', data)
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

async function clearAll() {
  try { await ElMessageBox.confirm(regionMode.value ? '清空后切块批改会恢复为整卷批改，确定清空？' : '清空题目清单后需重新添加，确定清空？', '清空', { type: 'warning', confirmButtonText: '清空', cancelButtonText: '取消' }) }
  catch { return }
  try {
    const { data } = await api.delete(`/assignments/${props.assignmentId}/questions`)
    questions.value = []
    activeIndex.value = -1
    ElMessage.success(data.message)
    emit('saved', data)
  } catch { /* 拦截器已提示 */ }
}
</script>

<template>
  <div v-loading="loading">
    <div class="region-layout">
      <div class="region-stage">
        <div class="paper-toolbar">
          <el-button size="small" :disabled="page <= 1 || !pages.length" aria-label="上一页" @click="stepPage(-1)"><ChevronLeft :size="15"/></el-button>
          <span class="chip">第 {{ page }} / {{ pages.length || 1 }} 页</span>
          <el-button size="small" :disabled="page >= pages.length" aria-label="下一页" @click="stepPage(1)"><ChevronRight :size="15"/></el-button>
          <el-button size="small" aria-label="缩小" @click="zoom = Math.max(0.6, zoom - 0.2)"><ZoomOut :size="15"/></el-button>
          <span class="chip num">{{ Math.round(zoom * 100) }}%</span>
          <el-button size="small" aria-label="放大" @click="zoom = Math.min(2.4, zoom + 0.2)"><ZoomIn :size="15"/></el-button>
          <el-button size="small" aria-label="适应宽度" title="适应宽度" @click="zoom = 1"><Maximize2 :size="15"/></el-button>
          <el-select v-model="sampleId" size="small" class="select-sm" placeholder="选择样卷" aria-label="样卷">
            <el-option v-for="f in files" :key="f.id" :label="f.original_name" :value="f.id"/>
          </el-select>
          <span class="spacer"></span>
          <span v-if="questions.length" class="chip">{{ locatedCount }} / {{ questions.length }} 题已定位</span>
          <el-button size="small" plain :loading="extracting" :disabled="!files.length" @click="extract"><Sparkles :size="14"/> AI 提取切块</el-button>
          <el-button size="small" plain :disabled="!files.length" @click="addManual"><Plus :size="14"/> 手动添加</el-button>
          <el-button size="small" type="primary" :loading="saving" @click="save"><CircleCheck :size="14"/> {{ regionMode ? '保存切块' : '保存题目清单' }}</el-button>
          <el-button v-if="questions.length" size="small" link type="danger" @click="clearAll"><Trash2 :size="13"/> 清空</el-button>
        </div>
        <div class="paper-stage">
          <div v-if="currentUrl" class="paper-sheet" :style="{ width: (zoom * 100) + '%' }">
            <div ref="canvasRef" class="region-canvas" @mousedown="onDown">
              <img :src="currentUrl" alt="样卷页面" draggable="false"/>
              <div v-for="{ q, i } in pageQuestions" :key="'b'+i" class="region-box interactive"
                   :class="{ active: activeIndex === i, invalid: regionMode && boxIssues[i]?.length }"
                   :style="{ left: (q.x * 100) + '%', top: (q.y * 100) + '%', width: (q.w * 100) + '%', height: (q.h * 100) + '%' }"
                   @mousedown="startMove($event, i)">
                <span>{{ q.question_no }}</span>
                <i class="region-resize" @mousedown="startResize($event, i)"></i>
              </div>
              <div v-if="drawing" class="region-box drawing"
                   :style="{ left: (drawing.x * 100) + '%', top: (drawing.y * 100) + '%', width: (drawing.w * 100) + '%', height: (drawing.h * 100) + '%' }"></div>
            </div>
          </div>
          <div v-else class="paper-empty">
            <Crosshair :size="22" style="vertical-align:-4px"/>
            {{ files.length ? '正在加载样卷页面…' : '请先上传至少一份答卷作为样卷，即可在卷面上拖拽框定题目区域，或使用「AI 提取切块」。' }}
          </div>
        </div>
        <p class="muted mt-3"><Crosshair :size="13" style="vertical-align:-2px"/> 空白处拖拽=新增框；拖动框=移动；右下角圆点=缩放；选中后按 Delete 删除。<b>切块批改只认框内内容，框外作答不计分</b>，整份作业共用一套参考答案 / 评分准则。</p>
      </div>

      <div class="q-list-col">
        <template v-if="regionMode">
          <div class="q-list-head">
            <span class="q-index">{{ questions.length }}</span>
            <b>切块列表</b>
            <span class="spacer"></span>
            <span v-if="issueCount" class="chip warn"><TriangleAlert :size="12" style="vertical-align:-2px"/> {{ issueCount }} 处需检查</span>
            <span v-else-if="questions.length" class="chip ok">切块正常</span>
          </div>
          <label class="field" style="margin:2px 0 10px">共用参考答案 / 评分准则
            <el-input v-model="sharedCriteria" type="textarea" :rows="5" maxlength="8000" show-word-limit
                      placeholder="整份作业共用，例如：&#10;第1题 75；第2题 46；第3题 42…（按题号列出答案与评分要点，切块批阅会按框内题号自动比对）"/>
          </label>
          <div v-if="!questions.length" class="empty-hint">还没有切块。点「AI 提取切块」自动识别，或在样卷上拖框。</div>
          <div v-for="(q, i) in questions" :key="'q'+i" class="q-row" :class="{ active: activeIndex === i }" @click="focusRow(i)">
            <div class="q-row-head">
              <span class="q-index" :class="{ warn: boxIssues[i]?.length }">{{ i + 1 }}</span>
              <el-input v-model="q.question_no" size="small" style="width:78px" aria-label="题号" placeholder="题号"/>
              <el-tag v-if="q.page_index >= 1 && q.w > 0" size="small" effect="plain" type="primary">P{{ q.page_index }}</el-tag>
              <el-tag v-else size="small" effect="plain" type="info">未定位</el-tag>
              <span class="spacer"></span>
              <el-button link size="small" aria-label="定位到该框" @click.stop="focusRow(i)"><Move :size="14"/></el-button>
              <el-button link type="danger" size="small" aria-label="删除该框" @click.stop="removeAt(i)"><Trash2 :size="14"/></el-button>
            </div>
            <p v-if="boxIssues[i]?.length" class="q-issue"><TriangleAlert :size="12"/> {{ boxIssues[i].join('；') }}</p>
          </div>
        </template>

        <template v-else>
          <div class="q-list-head">
            <span class="q-index">{{ questions.length }}</span>
            <b>题目清单</b>
            <span class="spacer"></span>
            <span v-if="regionMode" class="chip" :class="Math.abs(scoreSum - totalScore) < 0.01 ? 'ok' : 'warn'">分值合计 {{ scoreSum }} / {{ totalScore }}</span>
          </div>
          <div v-if="!questions.length" class="empty-hint">还没有题目。点「AI 提取切块」自动识别，或在样卷上拖框。</div>
          <div v-for="(q, i) in questions" :key="'q'+i" class="q-row" :class="{ active: activeIndex === i }" @click="focusRow(i)">
            <div class="q-row-head">
              <span class="q-index">{{ i + 1 }}</span>
              <el-input v-model="q.question_no" size="small" style="width:78px" aria-label="题号" placeholder="题号"/>
              <el-select v-model="q.question_type" size="small" style="width:104px" aria-label="题型">
                <el-option label="客观题" value="objective"/>
                <el-option label="主观题" value="subjective"/>
              </el-select>
              <el-tag v-if="q.page_index >= 1 && q.w > 0" size="small" effect="plain" type="primary">P{{ q.page_index }}</el-tag>
              <el-tag v-else size="small" effect="plain" type="info">未定位</el-tag>
              <span class="spacer"></span>
              <el-button link type="danger" size="small" aria-label="删除该题" @click.stop="removeAt(i)"><Trash2 :size="14"/></el-button>
            </div>
            <div class="q-row-grid">
              <el-input v-model="q.knowledge_point" size="small" placeholder="知识点，如「两位数乘法」" aria-label="知识点"/>
              <span class="q-score-label">分值</span>
              <el-input-number v-model="q.max_score" size="small" :min="0" :max="1000" :precision="1" controls-position="right" aria-label="该题分值"/>
            </div>
            <el-input v-model="q.stem" size="small" type="textarea" :rows="2" placeholder="题干（选填，智能批阅建议填写）" aria-label="题干"/>
            <el-input v-model="q.reference_answer" size="small" placeholder="参考答案（选填；智能批阅留空由 AI 自解）" aria-label="参考答案"/>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
