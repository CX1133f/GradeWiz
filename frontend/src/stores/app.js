import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import api, { setUnauthorizedHandler } from '../api'

export const SUBJECTS = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '地理', '政治', '其他']
export const MODE_LABELS = { whole: '整卷批改', region: '切块批改', smart: '智能批阅' }
export const VERDICT_LABELS = { correct: '正确', partial: '部分正确', wrong: '错误', unclear: '待人工判定' }
export const VERDICT_CREDIT = { correct: 1, partial: 0.5, wrong: 0, unclear: null }
export const VERDICT_TYPES = { correct: 'ok', partial: 'warn', wrong: 'danger', unclear: 'danger' }
export const DECISION_LABELS = { agreement: '双模型一致', arbitrated: '三模型仲裁', anomaly: '异常 · 待人工' }
export const DECISION_TYPES = { agreement: 'ok', partial: 'warn', arbitrated: 'primary', anomaly: 'danger' }

// ---------- 会话 ----------
export const token = ref(localStorage.getItem('zy_token') || '')
export const teacherName = ref(localStorage.getItem('zy_name') || '教师')
export const teacherInitial = computed(() => teacherName.value.trim().slice(0, 1) || '师')
export const health = ref(null)

export async function login(email, password) {
  const { data } = await api.post('/auth/login', { email, password })
  token.value = data.access_token
  teacherName.value = data.user?.display_name || '教师'
  localStorage.setItem('zy_token', token.value)
  localStorage.setItem('zy_name', teacherName.value)
}

export function logout() {
  localStorage.removeItem('zy_token')
  localStorage.removeItem('zy_name')
  token.value = ''
  teacherName.value = '教师'
  stopBatchPoll()
}

setUnauthorizedHandler(() => {
  if (!token.value) return
  logout()
  ElMessage.warning('登录状态已失效，请重新登录')
})

export async function checkHealth() {
  try {
    const base = api.defaults.baseURL.replace(/\/api\/v1$/, '')
    const { data } = await api.get('/health', { baseURL: base, silent: true, timeout: 6000 })
    health.value = data.ok
  } catch { health.value = false }
}

// ---------- 全局数据 ----------
export const pageLoading = ref(false)
export const dashboard = ref({})
export const classes = ref([])
export const assignments = ref([])
export const exams = ref([])
export const gradingConfig = ref(null)
export const aiSettings = ref(null)
export const busy = ref('')

export const homeworkList = computed(() => assignments.value.filter(a => !a.exam_id && a.grading_mode !== 'smart'))
export const smartList = computed(() => assignments.value.filter(a => a.grading_mode === 'smart' && !a.exam_id))
export const className = id => classes.value.find(c => c.id === id)?.name || ''
export const assignmentTitle = id => assignments.value.find(a => a.id === id)?.title || `作业 #${id}`

export async function loadAll() {
  pageLoading.value = true
  try {
    const [d, c, a, x, g, s] = await Promise.all([
      api.get('/dashboard', { silent: true }),
      api.get('/classes', { silent: true }),
      api.get('/assignments', { silent: true }),
      api.get('/exams', { silent: true }),
      api.get('/grading/config', { silent: true }).catch(() => ({ data: null })),
      api.get('/settings/ai', { silent: true }).catch(() => ({ data: null })),
    ])
    dashboard.value = d.data
    classes.value = c.data
    assignments.value = a.data
    exams.value = x.data
    gradingConfig.value = g.data
    if (s.data) aiSettings.value = normalizeSettings(s.data)
  } finally { pageLoading.value = false }
}

function normalizeSettings(raw) {
  const clean = { ...raw }
  for (const k of ['ocr_api_key', 'model1_api_key', 'model2_api_key', 'model3_api_key']) clean[k] = ''
  for (const k of ['model1_base_url', 'model2_base_url', 'model3_base_url', 'model1_provider', 'model2_provider',
    'model3_provider', 'ocr_provider', 'ocr_base_url', 'ocr_model']) if (clean[k] == null) clean[k] = ''
  return clean
}

export async function reloadAssignments() {
  const { data } = await api.get('/assignments', { silent: true })
  assignments.value = data
}
export async function reloadExams() {
  const { data } = await api.get('/exams', { silent: true })
  exams.value = data
}
export async function reloadClasses() {
  const { data } = await api.get('/classes', { silent: true })
  classes.value = data
}

// ---------- 批量批阅（跨页共享） ----------
const emptyBatch = { running: false, total: 0, done: 0, graded: 0, failed: 0, skipped: 0, cancelled: false, percent: 0, current_task: null, errors: [], finished_at: null }
export const batchState = ref({ ...emptyBatch })
let batchTimer = null

export function stopBatchPoll() { clearTimeout(batchTimer); batchTimer = null }
export function scheduleBatchPoll(delay = 1500) {
  stopBatchPoll()
  batchTimer = setTimeout(pollBatch, delay)
}

export async function pollBatch() {
  try {
    const { data } = await api.get('/grading/batch/status', { silent: true })
    batchState.value = data
    if (data.running) { scheduleBatchPoll(); return }
    stopBatchPoll()
    await loadAll()
    if (data.cancelled) ElMessage.warning(`批量批阅已停止：成功 ${data.graded} 份，${data.skipped || 0} 份回到待批阅`)
    else if (data.total) ElMessage.success(`批量批阅完成：成功 ${data.graded} 份${data.failed ? `，失败 ${data.failed} 份` : ''}`)
  } catch { scheduleBatchPoll(4000) }
}

export async function syncBatchStatus() {
  try {
    const { data } = await api.get('/grading/batch/status', { silent: true })
    batchState.value = data
    if (data.running) scheduleBatchPoll()
  } catch { /* 服务未就绪时忽略 */ }
}

export async function startBatch(payload) {
  const { data } = await api.post('/grading/tasks/run-batch', payload)
  batchState.value = { ...emptyBatch, ...data.state, running: true, total: data.total }
  scheduleBatchPoll()
  ElMessage.success(data.message)
  return data
}

export async function stopBatch() {
  const { data } = await api.post('/grading/batch/stop')
  ElMessage.info(data.message)
}

// ---------- 展示辅助 ----------
export const levelType = rate => rate == null ? 'info' : rate >= 85 ? 'ok' : rate >= 60 ? 'warn' : 'danger'
export const levelLabel = rate => rate == null ? '待评估' : rate >= 85 ? '掌握' : rate >= 60 ? '基本掌握' : '待巩固'
export const fmtRate = rate => rate == null ? '—' : `${rate}%`
export const fmtScore = (score, max) => score == null ? '—' : `${score}${max != null ? ` / ${max}` : ''}`
export const fmtTime = iso => iso ? iso.replace('T', ' ').slice(0, 16) : '—'
export const fmtSize = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`

export function downloadBlob(data, filename) {
  const url = URL.createObjectURL(data)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}