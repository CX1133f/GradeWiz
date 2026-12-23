<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, Layers, ChartNoAxesCombined, Settings2, Download, Trash2, CircleCheck } from 'lucide-vue-next'
import api from '../api'
import DetailHeader from '../components/DetailHeader.vue'
import SubmissionManager from '../components/SubmissionManager.vue'
import QuestionEditor from '../components/QuestionEditor.vue'
import AnalysisView from '../components/AnalysisView.vue'
import AdvicePanel from '../components/AdvicePanel.vue'
import CriteriaField from '../components/CriteriaField.vue'
import EmptyState from '../components/EmptyState.vue'
import { SUBJECTS, classes, MODE_LABELS, reloadAssignments, reloadExams, loadAll, downloadBlob, className } from '../stores/app'

const route = useRoute()
const router = useRouter()
const kind = computed(() => route.meta.kind || 'homework')
const entityId = computed(() => Number(route.params.id))
const backPath = computed(() => ({ homework: '/homework', exam: '/exams', smart: '/smart' })[kind.value])

const exam = ref(null)
const assignment = ref(null)
const files = ref([])
const questionList = ref([])
const TAB_VALUES = ['submissions', 'questions', 'analysis', 'settings']
const loading = ref(false)
const tab = ref(TAB_VALUES.includes(route.query.tab) ? route.query.tab : 'submissions')
const analysis = ref(null)
const analysisLoading = ref(false)
const saving = ref(false)
const form = ref({})

const isSmart = computed(() => kind.value === 'smart' || assignment.value?.grading_mode === 'smart')
// 非智能（作业 / 考试）的题目页签始终是「切块编辑器」（框 + 共用准则），不再显示逐题字段清单；
// 智能批阅保留题目清单（AI 需按题干自行解题）。
const editorMode = computed(() => isSmart.value ? 'list' : 'region')
const title = computed(() => kind.value === 'exam' ? exam.value?.title : assignment.value?.title)
const chips = computed(() => {
  const a = assignment.value
  if (!a) return []
  return [
    { text: MODE_LABELS[a.grading_mode], tone: a.grading_mode === 'smart' ? 'teal' : a.grading_mode === 'region' ? 'primary' : 'info' },
    { text: a.subject, tone: 'info' },
    ...(a.class_id ? [{ text: className(a.class_id), tone: 'info' }] : []),
    ...(kind.value === 'exam' && exam.value?.exam_date ? [{ text: exam.value.exam_date, tone: 'info' }] : []),
  ]
})
const tabs = computed(() => [
  { value: 'submissions', label: '答卷与批阅', icon: Upload, count: assignment.value?.file_count ?? 0 },
  { value: 'questions', label: isSmart.value ? '题目清单' : '题目与切块', icon: Layers, count: assignment.value?.question_count ?? 0 },
  { value: 'analysis', label: isSmart.value ? '学情分析' : '成绩分析', icon: ChartNoAxesCombined },
  { value: 'settings', label: '设置', icon: Settings2 },
])

async function load() {
  loading.value = true
  try {
    if (kind.value === 'exam') {
      const { data } = await api.get('/exams', { silent: true })
      exam.value = data.find(e => e.id === entityId.value) || null
      if (!exam.value) return
      let intakeId = exam.value.intake_assignment_id
      if (!intakeId) {
        const { data } = await api.post(`/exams/${exam.value.id}/intake`)
        intakeId = data.assignment_id
      }
      const list = await api.get('/assignments', { silent: true })
      assignment.value = list.data.find(a => a.id === intakeId) || null
    } else {
      const { data } = await api.get('/assignments', { silent: true })
      assignment.value = data.find(a => a.id === entityId.value) || null
    }
    if (assignment.value) {
      resetForm()
      const [f, q] = await Promise.all([
        api.get(`/assignments/${assignment.value.id}/files`, { silent: true }),
        api.get(`/assignments/${assignment.value.id}/questions`, { silent: true }),
      ])
      files.value = f.data
      questionList.value = q.data.questions || []
    }
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}

const allLocated = computed(() => questionList.value.length > 0 && questionList.value.every(q => q.page_index >= 1 && q.w > 0 && q.h > 0))
const hasReference = computed(() => !!form.value.grading_criteria || questionList.value.some(q => q.reference_answer))
async function setMode(mode) {
  try {
    await api.put(`/assignments/${assignment.value.id}`, { grading_mode: mode })
    await load()
    ElMessage.success(mode === 'region' ? '已启用切块批改：按题目框剪切逐题评分' : '已恢复整卷批改')
  } catch { /* 拦截器已提示 */ }
}

function resetForm() {
  const a = assignment.value
  form.value = {
    title: a.title, class_id: a.class_id ?? null, subject: a.subject, total_score: a.total_score,
    grading_mode: a.grading_mode, grading_criteria: a.grading_criteria || '', ocr_enabled: a.ocr_enabled !== false,
    exam_date: exam.value?.exam_date || '', status: exam.value?.status || 'created',
  }
}

onMounted(load)
watch(entityId, () => { tab.value = TAB_VALUES.includes(route.query.tab) ? route.query.tab : 'submissions'; analysis.value = null; load() })

async function loadAnalysis() {
  analysisLoading.value = true
  try {
    const url = kind.value === 'exam' ? `/exams/${entityId.value}/analysis` : `/assignments/${assignment.value.id}/analysis`
    const { data } = await api.get(url, { silent: true })
    analysis.value = data
  } catch { /* 拦截器已提示 */ } finally { analysisLoading.value = false }
}
watch(tab, value => router.replace({ query: { ...route.query, tab: value === 'submissions' ? undefined : value } }))
watch([tab, () => assignment.value?.id], ([t, id]) => { if (t === 'analysis' && id && !analysis.value) loadAnalysis() }, { immediate: true })

async function save() {
  saving.value = true
  try {
    if (kind.value === 'exam') {
      const { title: t, class_id, subject, total_score, grading_mode, grading_criteria, ocr_enabled, exam_date } = form.value
      await api.put(`/exams/${entityId.value}`, { title: t, class_id, subject, total_score, grading_mode, grading_criteria, ocr_enabled, exam_date })
      await reloadExams()
    } else {
      const { title: t, class_id, subject, total_score, grading_mode, grading_criteria, ocr_enabled } = form.value
      await api.put(`/assignments/${assignment.value.id}`, { title: t, class_id, subject, total_score, grading_mode, grading_criteria, ocr_enabled })
      await reloadAssignments()
    }
    await load()
    ElMessage.success('已保存')
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

async function remove() {
  const label = kind.value === 'exam' ? '考试' : '批阅'
  try { await ElMessageBox.confirm(`删除${label}「${title.value}」？其答卷文件与批阅成绩将一并删除，不可恢复。`, `删除${label}`, { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  try {
    if (kind.value === 'exam') await api.delete(`/exams/${entityId.value}`)
    else await api.delete(`/assignments/${assignment.value.id}`)
    await Promise.all([reloadAssignments(), reloadExams(), loadAll()])
    ElMessage.success('已删除')
    router.push(backPath.value)
  } catch { /* 拦截器已提示 */ }
}

async function exportScores() {
  try {
    const url = kind.value === 'exam' ? `/exams/${entityId.value}/export` : `/assignments/${assignment.value.id}/export`
    const { data } = await api.get(url, { responseType: 'blob' })
    downloadBlob(data, `${title.value}-成绩单.csv`)
    ElMessage.success('成绩单已导出')
  } catch { /* 拦截器已提示 */ }
}
async function onChanged() { await load() }
</script>

<template>
  <div v-loading="loading && !assignment">
    <template v-if="assignment">
      <DetailHeader :back="backPath" :title="title || '加载中'" :subtitle="`满分 ${assignment.total_score} · ${assignment.file_count} 份答卷 · ${assignment.confirmed_count} 份已确认`" :chips="chips">
        <template #actions>
          <el-button :disabled="!assignment.task_count" @click="exportScores"><Download :size="15"/> 导出成绩单</el-button>
          <el-button link type="danger" @click="remove"><Trash2 :size="15"/> 删除</el-button>
        </template>
      </DetailHeader>

      <div v-if="!isSmart && !hasReference" class="hint-box warn mb-4">
        未提供参考答案：作业 / 试卷批改按「学生答案 vs 参考答案」比较给分，缺少参考答案时该题会转人工。请在「设置」上传答案文件，或在「题目与切块」为每题填写参考答案。
      </div>

      <div class="subtabs" role="tablist">
        <button v-for="t in tabs" :key="t.value" type="button" role="tab" :aria-selected="tab === t.value"
                :class="{ active: tab === t.value }" @click="tab = t.value">
          <component :is="t.icon" :size="15"/> {{ t.label }}
          <span v-if="t.count != null" class="count">{{ t.count }}</span>
        </button>
      </div>

      <SubmissionManager v-if="tab === 'submissions'" :assignment-id="assignment.id" :exam-id="kind === 'exam' ? entityId : null" @changed="onChanged"/>

      <section v-else-if="tab === 'questions'" class="panel">
        <div class="panel-head">
          <div>
            <h3>{{ isSmart ? '题目清单' : '题目与切块' }}</h3>
            <p>{{ isSmart ? 'AI 自动提取题目并自行解题；可手动补充题干、题型与知识点' : '在样卷上框定题目区域；启用切块批改后按框剪切逐题评分' }}</p>
          </div>
          <div class="panel-tools">
            <span class="chip" :class="assignment.grading_mode === 'region' ? 'primary' : 'info'">{{ MODE_LABELS[assignment.grading_mode] }}</span>
            <el-button v-if="!isSmart && assignment.grading_mode !== 'region' && allLocated" size="small" type="primary" plain @click="setMode('region')"><Layers :size="14"/> 启用切块批改</el-button>
            <el-button v-if="!isSmart && assignment.grading_mode === 'region'" size="small" plain @click="setMode('whole')">恢复整卷批改</el-button>
          </div>
        </div>
        <QuestionEditor :assignment-id="assignment.id" :editor-mode="editorMode" :total-score="assignment.total_score"
                        :files="files" @saved="onChanged"/>
      </section>

      <div v-else-if="tab === 'analysis'" v-loading="analysisLoading">
        <AnalysisView v-if="analysis" :analysis="analysis" :show-insights="false"/>
        <EmptyState v-else-if="!analysisLoading" :icon="ChartNoAxesCombined" title="暂无分析数据" text="完成批阅后这里会展示逐题平均分、知识点掌握与成绩分布。"/>
        <AdvicePanel class="mt-5" :scope="kind === 'exam' ? 'exam' : 'assignment'" :scope-id="kind === 'exam' ? entityId : assignment.id"/>
      </div>

      <section v-else class="panel">
        <div class="panel-head"><div><h3>批阅设置</h3><p>修改满分仅影响后续新任务；已有批阅任务保持原满分</p></div></div>
        <div class="form-grid cols-3">
          <label class="field">名称<el-input v-model="form.title"/></label>
          <label class="field">所属班级<el-select v-model="form.class_id" clearable placeholder="选择班级"><el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/></el-select></label>
          <label class="field">学科<el-select v-model="form.subject"><el-option v-for="s in SUBJECTS" :key="s" :label="s" :value="s"/></el-select></label>
          <label class="field">满分<el-input-number v-model="form.total_score" :min="1" :max="1000"/></label>
          <label v-if="kind === 'exam'" class="field">考试日期<el-date-picker v-model="form.exam_date" value-format="YYYY-MM-DD"/></label>
          <label v-if="!isSmart" class="field">批改方式
            <el-radio-group v-model="form.grading_mode" size="small">
              <el-radio-button value="whole">整卷批改</el-radio-button>
              <el-radio-button value="region">切块批改</el-radio-button>
            </el-radio-group>
          </label>
          <label class="field">文字识别（OCR）<el-switch v-model="form.ocr_enabled"/></label>
        </div>
        <div v-if="!isSmart" class="mt-5"><CriteriaField v-model="form.grading_criteria" :rows="4"/></div>
        <div v-else class="hint-box teal mt-5">智能批阅无需参考答案：AI 会先自行解题，再判断学生作答的对错与完整度。</div>
        <el-button class="mt-5" type="primary" :loading="saving" @click="save"><CircleCheck :size="15"/> 保存设置</el-button>
      </section>
    </template>
    <EmptyState v-else-if="!loading" :icon="Settings2" title="未找到该记录" text="它可能已被删除。">
      <el-button type="primary" plain @click="router.push(backPath)">返回列表</el-button>
    </EmptyState>
  </div>
</template>