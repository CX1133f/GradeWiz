<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, BookOpen, Trash2 } from 'lucide-vue-next'
import api from '../api'
import EntityCard from '../components/EntityCard.vue'
import CriteriaField from '../components/CriteriaField.vue'
import EmptyState from '../components/EmptyState.vue'
import FormCardModal from '../components/FormCardModal.vue'
import { SUBJECTS, classes, homeworkList, busy, reloadAssignments, MODE_LABELS, className } from '../stores/app'

const router = useRouter()
const createOpen = ref(false)
const emptyForm = () => ({ title: '', class_id: null, subject: '数学', grading_mode: 'whole', total_score: 100, grading_criteria: '', ocr_enabled: true })
const form = ref(emptyForm())

async function create() {
  if (!form.value.title.trim()) { ElMessage.warning('请先填写作业名称'); return }
  busy.value = 'create'
  try {
    const f = form.value
    const { data } = await api.post('/assignments', {
      title: f.title.trim(), class_id: f.class_id || null, subject: f.subject, assignment_type: 'homework',
      grading_mode: f.grading_mode, total_score: f.total_score, grading_criteria: f.grading_criteria, ocr_enabled: f.ocr_enabled,
    })
    form.value = emptyForm()
    createOpen.value = false
    await reloadAssignments()
    ElMessage.success('作业已创建')
    router.push(`/homework/${data.id}`)
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}

async function remove(row) {
  try { await ElMessageBox.confirm(`删除作业「${row.title}」？其 ${row.file_count} 份答卷与全部批阅任务将一并删除，不可恢复。`, '删除作业', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busy.value = 'del-' + row.id
  try {
    await api.delete(`/assignments/${row.id}`)
    await reloadAssignments()
    ElMessage.success('作业已删除')
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}

const cards = computed(() => homeworkList.value.map(a => ({
  ...a,
  chips: [
    { text: MODE_LABELS[a.grading_mode], tone: a.grading_mode === 'region' ? 'primary' : 'info' },
    { text: a.subject, tone: 'info' },
    ...(a.class_id ? [{ text: className(a.class_id), tone: 'info' }] : []),
  ],
  stats: [
    { label: '满分', value: a.total_score },
    { label: '答卷', value: a.file_count },
    { label: '题目', value: a.question_count },
  ],
  progress: { done: a.confirmed_count, total: a.task_count },
})))
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">作业批改</h1>
      <p class="page-desc">创建作业并上传学生答卷，按「学生答案 vs 参考答案」比较给分（需提供参考答案或评分细则）。整卷批改对整页评分；切块批改按题目块剪切逐题评分。点击卡片进入详情。</p>
    </div>
    <div class="page-head-actions">
      <el-button type="primary" @click="createOpen = true">
        <Plus :size="15"/> 创建作业
      </el-button>
    </div>
  </div>

  <FormCardModal v-model="createOpen" title="创建作业" subtitle="创建后自动进入详情页上传答卷、配置题目" width="820px">
    <div class="form-grid cols-4">
      <label class="field">作业名称<el-input v-model="form.title" placeholder="例如：第三单元课后练习"/></label>
      <label class="field">所属班级<el-select v-model="form.class_id" clearable placeholder="选择班级"><el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/></el-select></label>
      <label class="field">学科<el-select v-model="form.subject"><el-option v-for="s in SUBJECTS" :key="s" :label="s" :value="s"/></el-select></label>
      <label class="field">满分<el-input-number v-model="form.total_score" :min="1" :max="1000"/></label>
    </div>
    <div class="inline-form mt-4">
      <span class="switch-item">批改方式
        <el-radio-group v-model="form.grading_mode" size="small">
          <el-radio-button value="whole">整卷批改</el-radio-button>
          <el-radio-button value="region">切块批改</el-radio-button>
        </el-radio-group>
      </span>
      <span class="switch-item">文字识别（OCR）<el-switch v-model="form.ocr_enabled"/></span>
    </div>
    <div class="mt-4"><CriteriaField v-model="form.grading_criteria"/></div>
    <template #footer>
      <el-button @click="createOpen = false">取消</el-button>
      <el-button type="primary" :loading="busy === 'create'" @click="create"><Plus :size="16"/> 创建并进入详情</el-button>
    </template>
  </FormCardModal>

  <div class="card-grid">
    <EntityCard v-for="a in cards" :key="a.id" :title="a.title" :subtitle="`${a.subject} · 创建于 ${a.created_at.slice(0, 10)}`"
                :chips="a.chips" :stats="a.stats" :progress="a.progress" :to="`/homework/${a.id}`">
      <template #actions>
        <el-button link type="danger" :loading="busy === 'del-' + a.id" @click="remove(a)"><Trash2 :size="13"/> 删除</el-button>
      </template>
    </EntityCard>
  </div>
  <EmptyState v-if="!cards.length" :icon="BookOpen" title="还没有作业" text="点击右上角「创建作业」，创建后即可上传答卷并启动三模型批阅。">
    <el-button type="primary" plain @click="createOpen = true"><Plus :size="14"/> 创建作业</el-button>
  </EmptyState>
</template>