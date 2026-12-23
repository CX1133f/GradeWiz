<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshCw, ScanText, TriangleAlert, Upload, Eye, Play, Trash2, ListChecks, Inbox } from 'lucide-vue-next'
import api from '../api'
import UploadZone from '../components/UploadZone.vue'
import EmptyState from '../components/EmptyState.vue'
import GradingProgress from '../components/GradingProgress.vue'
import {
  assignments, exams, classes, homeworkList, smartList, batchState, startBatch, stopBatch, syncBatchStatus, loadAll,
  MODE_LABELS, fmtScore, fmtRate, fmtTime,
} from '../stores/app'

const route = useRoute()
const router = useRouter()
const tasks = ref([])
const loading = ref(false)
const runningId = ref(null)
const busyId = ref('')
const status = ref(route.query.status || 'all')
const taskType = ref(route.query.type || '')
const assignmentId = ref(route.query.assignment ? Number(route.query.assignment) : null)
const examId = ref(route.query.exam ? Number(route.query.exam) : null)
const classId = ref(route.query.class ? Number(route.query.class) : null)
const uploadOpen = ref(!!route.query.upload)
const uploadAssignment = ref(assignmentId.value)
const progressDetail = ref({})
let pollTimer = null
let progressTimer = null

const TYPE_OPTIONS = [
  { value: 'homework', label: '作业批改' },
  { value: 'exam', label: '试卷批改' },
  { value: 'smart', label: '智能阅卷' },
]
const typeMatch = (t, type) => type === 'exam' ? !!t.exam_id
  : type === 'smart' ? !t.exam_id && t.grading_mode === 'smart'
  : !t.exam_id && t.grading_mode !== 'smart'
const secondOptions = computed(() => taskType.value === 'homework' ? homeworkList.value
  : taskType.value === 'exam' ? exams.value
  : taskType.value === 'smart' ? smartList.value : [])
const secondPlaceholder = computed(() => ({ homework: '全部作业', exam: '全部试卷', smart: '全部批阅' })[taskType.value] || '请先选择批改类型')
const entityId = computed({
  get: () => taskType.value === 'exam' ? examId.value : assignmentId.value,
  set: v => { if (taskType.value === 'exam') examId.value = v; else assignmentId.value = v },
})
function onTypeChange() { assignmentId.value = null; examId.value = null }
function inferType(assignment) { return assignment?.exam_id ? 'exam' : assignment?.grading_mode === 'smart' ? 'smart' : assignment ? 'homework' : '' }

const typeFiltered = computed(() => taskType.value ? tasks.value.filter(t => typeMatch(t, taskType.value)) : tasks.value)
const filters = computed(() => [
  { value: 'all', label: '全部', count: typeFiltered.value.length },
  { value: 'queued', label: '待批阅', count: typeFiltered.value.filter(t => ['queued', 'failed'].includes(t.status)).length },
  { value: 'pending', label: '待复核', count: typeFiltered.value.filter(t => !t.confirmed && t.item_count).length },
  { value: 'anomaly', label: '异常待评', count: typeFiltered.value.filter(t => t.anomaly_count && !t.confirmed).length },
  { value: 'confirmed', label: '已确认', count: typeFiltered.value.filter(t => t.confirmed).length },
])
const filtered = computed(() => {
  if (status.value === 'queued') return typeFiltered.value.filter(t => ['queued', 'failed'].includes(t.status))
  if (status.value === 'pending') return typeFiltered.value.filter(t => !t.confirmed && t.item_count)
  if (status.value === 'anomaly') return typeFiltered.value.filter(t => t.anomaly_count && !t.confirmed)
  if (status.value === 'confirmed') return typeFiltered.value.filter(t => t.confirmed)
  return typeFiltered.value
})
const processing = computed(() => tasks.value.filter(t => t.status === 'processing'))
const currentProgress = computed(() => processing.value[0] || null)

const STATUS = {
  queued: { label: '待批阅', type: 'info' },
  processing: { label: '批阅中', type: 'primary' },
  needs_review: { label: '待复核', type: 'warn' },
  completed: { label: '已确认', type: 'ok' },
  failed: { label: '批阅失败', type: 'danger' },
}
const statusOf = row => row.confirmed ? STATUS.completed : (STATUS[row.status] || { label: row.status, type: 'info' })

async function load() {
  loading.value = true
  try {
    const params = { limit: 200 }
    if (assignmentId.value) params.assignment_id = assignmentId.value
    if (examId.value) params.exam_id = examId.value
    if (classId.value) params.class_id = classId.value
    const { data } = await api.get('/grading/tasks', { params, silent: true })
    tasks.value = data
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}

function schedulePoll() {
  clearTimeout(pollTimer)
  if (processing.value.length || batchState.value.running) pollTimer = setTimeout(async () => { await load(); schedulePoll() }, 2500)
}
async function pollProgress() {
  if (!currentProgress.value) { progressDetail.value = {}; return }
  try {
    const { data } = await api.get(`/grading/tasks/${currentProgress.value.id}/progress`, { silent: true })
    progressDetail.value = data
  } catch { /* 下一轮重试 */ }
}

onMounted(async () => {
  await load()
  if (!taskType.value && assignmentId.value) taskType.value = inferType(assignments.value.find(a => a.id === assignmentId.value))
  if (!taskType.value && examId.value) taskType.value = 'exam'
  syncUrl()
  syncBatchStatus()
  schedulePoll()
  progressTimer = setInterval(pollProgress, 1200)
})
onBeforeUnmount(() => { clearTimeout(pollTimer); clearInterval(progressTimer) })
watch([assignmentId, examId, classId], () => { load() })
watch(taskType, () => { onTypeChange() })
watch(processing, schedulePoll)
watch(() => batchState.value.running, schedulePoll)
function syncUrl() {
  router.replace({ query: {
    status: status.value === 'all' ? undefined : status.value,
    type: taskType.value || undefined,
    assignment: assignmentId.value || undefined,
    exam: examId.value || undefined,
    class: classId.value || undefined,
    upload: uploadOpen.value ? 1 : undefined,
  } })
}
watch([status, taskType, assignmentId, examId, classId, uploadOpen], syncUrl)
// 外部跳转（工作台/详情页带新筛选进来）时同步本地状态，同值写入不会触发重复加载
watch(() => route.query, q => {
  status.value = q.status || 'all'
  taskType.value = q.type || ''
  assignmentId.value = q.assignment ? Number(q.assignment) : null
  examId.value = q.exam ? Number(q.exam) : null
  classId.value = q.class ? Number(q.class) : null
  uploadOpen.value = !!q.upload
})

async function run(row) {
  runningId.value = row.id
  try {
    await api.post(`/grading/tasks/${row.id}/run`)
    ElMessage.success('批阅已启动')
    await load()
    schedulePoll()
  } catch { /* 拦截器已提示 */ } finally { runningId.value = null }
}
async function cancel(row) {
  try { await api.post(`/grading/tasks/${row.id}/cancel`) } catch { /* 拦截器已提示 */ }
  await load()
}
async function remove(row) {
  try { await ElMessageBox.confirm(`删除批阅任务 #${row.id}？答卷文件会保留，可重新发起批阅。`, '删除任务', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busyId.value = 'del-' + row.id
  try {
    await api.delete(`/grading/tasks/${row.id}`)
    await load()
    ElMessage.success('任务已删除')
  } catch { /* 拦截器已提示 */ } finally { busyId.value = '' }
}
async function batch() {
  try {
    await startBatch(examId.value ? { exam_id: examId.value } : { assignment_id: assignmentId.value })
    await load()
    schedulePoll()
  } catch { /* 拦截器已提示 */ }
}
async function stop() {
  try { await ElMessageBox.confirm('停止后剩余答卷不再批阅，当前份会在下一个进度节点中止并回到待批阅。确定停止？', '停止批量批阅', { type: 'warning', confirmButtonText: '停止', cancelButtonText: '继续批阅' }) }
  catch { return }
  await stopBatch()
}
async function onUploaded() {
  await Promise.all([load(), loadAll()])
  uploadOpen.value = false
  schedulePoll()
}
const open = row => router.push(`/tasks/${row.id}`)
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">批阅任务</h1>
      <p class="page-desc">批量上传答卷后在此启动批阅；点击任务可在原卷上查看批阅痕迹与三模型评分。</p>
    </div>
    <div class="page-head-actions">
      <el-button @click="uploadOpen = !uploadOpen"><Upload :size="15"/> {{ uploadOpen ? '收起上传' : '批量上传答卷' }}</el-button>
      <el-button v-if="!batchState.running" type="primary" @click="batch"><ScanText :size="15"/> 批量批阅</el-button>
      <el-button v-else type="danger" plain @click="stop"><TriangleAlert :size="15"/> 停止批量</el-button>
      <el-button :loading="loading" @click="load"><RefreshCw :size="15"/> 刷新</el-button>
    </div>
  </div>

  <section v-if="uploadOpen" class="panel mb-5">
    <div class="panel-head">
      <div><h3>批量上传答卷</h3><p>选择作业后一次上传多份答卷，系统自动创建批阅任务并按文件名匹配学生档案。</p></div>
      <el-select v-model="uploadAssignment" filterable placeholder="选择作业 / 试卷" class="select-sm" aria-label="上传目标作业">
        <el-option v-for="a in assignments" :key="a.id" :label="`${a.title}（${MODE_LABELS[a.grading_mode]}）`" :value="a.id"/>
      </el-select>
    </div>
    <UploadZone :assignment-id="uploadAssignment" @uploaded="onUploaded"/>
  </section>

  <div v-if="batchState.running || batchState.finished_at" class="batch-bar">
    <div class="batch-head">
      <span>{{ batchState.running ? (batchState.current_task ? `正在批阅任务 #${batchState.current_task}` : '准备中…') : (batchState.cancelled ? `已停止：成功 ${batchState.graded} 份，${batchState.skipped || 0} 份回到待批阅` : `批量批阅完成：成功 ${batchState.graded} 份${batchState.failed ? `，失败 ${batchState.failed} 份` : ''}`) }}</span>
      <span class="num">{{ batchState.done }} / {{ batchState.total }}</span>
    </div>
    <el-progress :percentage="batchState.percent || 0" :stroke-width="8" :status="batchState.running ? undefined : (batchState.failed ? 'warning' : 'success')"/>
    <div v-if="batchState.errors?.length" class="batch-errors">最近错误：{{ batchState.errors.slice(-2).join('；') }}</div>
  </div>

  <GradingProgress v-if="currentProgress" class="mb-5" :detail="progressDetail" :status="currentProgress.status"/>

  <div class="toolbar">
    <el-select v-model="taskType" clearable placeholder="全部类型" class="select-sm" aria-label="批改类型" @change="onTypeChange">
      <el-option v-for="t in TYPE_OPTIONS" :key="t.value" :label="t.label" :value="t.value"/>
    </el-select>
    <el-select v-model="entityId" clearable filterable :disabled="!taskType" :placeholder="secondPlaceholder" class="select-sm" aria-label="按作业或试卷筛选">
      <el-option v-for="e in secondOptions" :key="e.id" :label="e.title" :value="e.id"/>
    </el-select>
    <el-select v-model="classId" clearable filterable placeholder="全部班级" class="select-sm" aria-label="按班级筛选">
      <el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/>
    </el-select>
    <div class="segmented" role="tablist" aria-label="按状态筛选">
      <button v-for="f in filters" :key="f.value" type="button" role="tab" :aria-selected="status === f.value"
              :class="{ active: status === f.value }" @click="status = f.value">{{ f.label }} <span class="count">{{ f.count }}</span></button>
    </div>
  </div>

  <section class="panel">
    <el-table :data="filtered" v-loading="loading" empty-text="暂无批阅任务" @row-click="open" style="cursor:pointer">
      <el-table-column label="任务" width="70">
        <template #default="s"><span class="num cell-main">#{{ s.row.id }}</span></template>
      </el-table-column>
      <el-table-column label="学生" min-width="110">
        <template #default="s">
          <div class="cell-main">{{ s.row.student_name || '未识别' }}</div>
          <div class="cell-sub">{{ s.row.student_no || s.row.file_name || '—' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="作业 / 方式" min-width="160" show-overflow-tooltip>
        <template #default="s">
          <div>{{ s.row.assignment_title }}</div>
          <span class="chip" :class="s.row.grading_mode === 'smart' ? 'teal' : s.row.grading_mode === 'region' ? 'primary' : 'info'">{{ MODE_LABELS[s.row.grading_mode] }}</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="150">
        <template #default="s">
          <div class="row" style="gap:6px">
            <span class="chip" :class="statusOf(s.row).type"><i v-if="s.row.status === 'processing'" class="dot live"></i>{{ statusOf(s.row).label }}</span>
            <span v-if="s.row.anomaly_count" class="chip danger">{{ s.row.anomaly_count }} 题异常</span>
          </div>
          <el-progress v-if="s.row.status === 'processing'" :percentage="s.row.progress" :stroke-width="4" :show-text="false" class="mt-2"/>
        </template>
      </el-table-column>
      <el-table-column label="得分 / 正确率" width="118">
        <template #default="s">
          <div class="num cell-main">{{ s.row.grading_mode === 'smart' ? fmtRate(s.row.accuracy) : fmtScore(s.row.score ?? s.row.ai_score, s.row.max_score) }}</div>
          <div class="cell-sub">{{ s.row.grading_mode === 'smart' ? `掌握 ${fmtRate(s.row.mastery)}` : `正确率 ${fmtRate(s.row.accuracy)}` }}</div>
        </template>
      </el-table-column>
      <el-table-column label="三模型共识" width="168">
        <template #default="s">
          <div v-if="s.row.item_count" class="cell-sub nowrap">
            一致 {{ s.row.consensus.agreement || 0 }} · 仲裁 {{ s.row.consensus.arbitrated || 0 }} · <span style="color:var(--danger)">异常 {{ s.row.consensus.anomaly || 0 }}</span>
          </div>
          <span v-else class="muted">尚未批阅</span>
        </template>
      </el-table-column>
      <el-table-column label="上传时间" width="112">
        <template #default="s"><span class="cell-sub">{{ fmtTime(s.row.created_at) }}</span></template>
      </el-table-column>
      <el-table-column label="操作" width="214">
        <template #default="s">
          <div class="row nowrap" style="gap:6px">
            <el-button link type="primary" @click.stop="open(s.row)"><Eye :size="13"/> 详情</el-button>
            <el-button v-if="s.row.status !== 'processing'" link type="primary" :loading="runningId === s.row.id"
                       :disabled="s.row.confirmed || batchState.running" @click.stop="run(s.row)">
              <Play :size="13"/> {{ s.row.status === 'failed' ? '重跑' : '批阅' }}
            </el-button>
            <el-button v-else link type="warning" @click.stop="cancel(s.row)">取消</el-button>
            <el-button link type="danger" :loading="busyId === 'del-' + s.row.id" :disabled="s.row.status === 'processing'"
                       :aria-label="`删除任务 #${s.row.id}`" @click.stop="remove(s.row)"><Trash2 :size="13"/></el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <EmptyState v-if="!loading && !filtered.length" :icon="ListChecks" title="没有符合条件的任务"
                text="先在「作业批改 / 试卷批改 / 智能批阅」上传答卷，或点上方「批量上传答卷」。">
      <el-button size="small" type="primary" plain @click="uploadOpen = true"><Upload :size="14"/> 批量上传答卷</el-button>
    </EmptyState>
  </section>
</template>