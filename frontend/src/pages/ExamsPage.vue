<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, FileCheck, Trash2, ScanText } from 'lucide-vue-next'
import api from '../api'
import EntityCard from '../components/EntityCard.vue'
import CriteriaField from '../components/CriteriaField.vue'
import EmptyState from '../components/EmptyState.vue'
import FormCardModal from '../components/FormCardModal.vue'
import { SUBJECTS, classes, exams, busy, reloadExams, MODE_LABELS, className, startBatch, batchState } from '../stores/app'

const router = useRouter()
const createOpen = ref(false)
const emptyForm = () => ({ title: '', class_id: null, subject: '数学', exam_date: '', total_score: 100, grading_mode: 'region', grading_criteria: '', ocr_enabled: true })
const form = ref(emptyForm())

async function create() {
  if (!form.value.title.trim()) { ElMessage.warning('请先填写考试名称'); return }
  busy.value = 'create'
  try {
    const f = form.value
    const { data } = await api.post('/exams', {
      title: f.title.trim(), class_id: f.class_id || null, subject: f.subject, exam_date: f.exam_date || '',
      total_score: f.total_score, grading_mode: f.grading_mode, grading_criteria: f.grading_criteria, ocr_enabled: f.ocr_enabled,
    })
    form.value = emptyForm()
    createOpen.value = false
    await reloadExams()
    ElMessage.success('考试已创建')
    router.push(`/exams/${data.id}`)
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}

async function remove(row) {
  try { await ElMessageBox.confirm(`删除考试「${row.title}」？其收卷作业、答卷文件与批阅成绩将一并删除，不可恢复。`, '删除考试', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busy.value = 'del-' + row.id
  try {
    await api.delete(`/exams/${row.id}`)
    await reloadExams()
    ElMessage.success('考试已删除')
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
async function batch(row) {
  try {
    await startBatch({ exam_id: row.id })
    router.push(`/tasks?exam=${row.id}`)
  } catch { /* 拦截器已提示 */ }
}

const cards = computed(() => exams.value.map(e => ({
  ...e,
  chips: [
    { text: MODE_LABELS[e.grading_mode], tone: e.grading_mode === 'region' ? 'primary' : 'info' },
    { text: e.subject, tone: 'info' },
    ...(e.exam_date ? [{ text: e.exam_date, tone: 'info' }] : []),
    ...(e.class_id ? [{ text: className(e.class_id), tone: 'info' }] : []),
  ],
  stats: [
    { label: '满分', value: e.total_score },
    { label: '答卷', value: e.task_count },
    { label: '已确认', value: e.confirmed_count },
  ],
  progress: { done: e.confirmed_count, total: e.task_count },
})))
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">试卷批改</h1>
      <p class="page-desc">创建考试后系统自动维护收卷作业：上传答卷、配置切块、批量批阅与整场成绩导出都在考试详情页闭环完成。评分按「学生答案 vs 参考答案」比较，请提供参考答案或评分细则。</p>
    </div>
    <div class="page-head-actions">
      <el-button type="primary" @click="createOpen = true">
        <Plus :size="15"/> 创建考试
      </el-button>
    </div>
  </div>

  <FormCardModal v-model="createOpen" title="创建考试" subtitle="推荐考试使用切块批改：逐题评分后可按题汇总平均分与知识点" width="820px">
    <div class="form-grid cols-3">
      <label class="field">考试名称<el-input v-model="form.title" placeholder="例如：期中考试"/></label>
      <label class="field">班级<el-select v-model="form.class_id" clearable placeholder="选择班级"><el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/></el-select></label>
      <label class="field">学科<el-select v-model="form.subject"><el-option v-for="s in SUBJECTS" :key="s" :label="s" :value="s"/></el-select></label>
      <label class="field">考试日期<el-date-picker v-model="form.exam_date" value-format="YYYY-MM-DD" placeholder="选择日期"/></label>
      <label class="field">满分<el-input-number v-model="form.total_score" :min="1" :max="1000"/></label>
      <label class="field">批改方式
        <el-radio-group v-model="form.grading_mode" size="small">
          <el-radio-button value="region">切块批改</el-radio-button>
          <el-radio-button value="whole">整卷批改</el-radio-button>
        </el-radio-group>
      </label>
    </div>
    <div class="inline-form mt-4">
      <span class="switch-item">文字识别（OCR）<el-switch v-model="form.ocr_enabled"/></span>
    </div>
    <div class="mt-4"><CriteriaField v-model="form.grading_criteria"/></div>
    <template #footer>
      <el-button @click="createOpen = false">取消</el-button>
      <el-button type="primary" :loading="busy === 'create'" @click="create"><Plus :size="16"/> 创建并进入详情</el-button>
    </template>
  </FormCardModal>

  <div class="card-grid">
    <EntityCard v-for="e in cards" :key="e.id" :title="e.title" :subtitle="`${e.subject} · ${e.exam_date || '未设日期'}`"
                :chips="e.chips" :stats="e.stats" :progress="e.progress" :to="`/exams/${e.id}`">
      <template #actions>
        <el-button link type="primary" :disabled="batchState.running || !e.task_count" @click="batch(e)"><ScanText :size="13"/> 批量批阅</el-button>
        <el-button link type="danger" :loading="busy === 'del-' + e.id" @click="remove(e)"><Trash2 :size="13"/> 删除</el-button>
      </template>
    </EntityCard>
  </div>
  <EmptyState v-if="!cards.length" :icon="FileCheck" title="还没有考试" text="创建考试后可上传整场答卷并批量批阅。">
    <el-button type="primary" plain @click="createOpen = true"><Plus :size="14"/> 创建考试</el-button>
  </EmptyState>
</template>