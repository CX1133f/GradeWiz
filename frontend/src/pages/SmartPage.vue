<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, ScanText, Trash2, Bot, Sparkles } from 'lucide-vue-next'
import api from '../api'
import EntityCard from '../components/EntityCard.vue'
import EmptyState from '../components/EmptyState.vue'
import FormCardModal from '../components/FormCardModal.vue'
import { SUBJECTS, classes, smartList, busy, reloadAssignments, className, startBatch, batchState } from '../stores/app'

const router = useRouter()
const createOpen = ref(false)
const form = ref({ title: '', class_id: null, subject: '数学', ocr_enabled: true })

async function create() {
  if (!form.value.title.trim()) { ElMessage.warning('请先填写批阅名称'); return }
  busy.value = 'create'
  try {
    const f = form.value
    const { data } = await api.post('/assignments', {
      title: f.title.trim(), class_id: f.class_id || null, subject: f.subject, assignment_type: 'homework',
      grading_mode: 'smart', total_score: 100, grading_criteria: '', ocr_enabled: f.ocr_enabled,
    })
    form.value = { title: '', class_id: null, subject: '数学', ocr_enabled: true }
    createOpen.value = false
    await reloadAssignments()
    ElMessage.success('已创建智能批阅')
    router.push(`/smart/${data.id}`)
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
async function remove(row) {
  try { await ElMessageBox.confirm(`删除智能批阅「${row.title}」？其答卷与批阅结果将一并删除，不可恢复。`, '删除', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busy.value = 'del-' + row.id
  try {
    await api.delete(`/assignments/${row.id}`)
    await reloadAssignments()
    ElMessage.success('已删除')
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
async function batch(row) {
  try {
    await startBatch({ assignment_id: row.id })
    router.push(`/tasks?assignment=${row.id}`)
  } catch { /* 拦截器已提示 */ }
}

const cards = computed(() => smartList.value.map(a => ({
  ...a,
  chips: [
    { text: '只判对错', tone: 'teal' },
    { text: a.subject, tone: 'info' },
    ...(a.class_id ? [{ text: className(a.class_id), tone: 'info' }] : []),
  ],
  stats: [
    { label: '题目', value: a.question_count || '待提取' },
    { label: '答卷', value: a.file_count },
    { label: '已确认', value: a.confirmed_count },
  ],
  progress: { done: a.confirmed_count, total: a.task_count },
})))
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">智能批阅</h1>
      <p class="page-desc">把含题目与学生作答的答卷一并上传，无需参考答案：AI 对每份答卷分别提取题目并先自己解题，再判断学生作答的对错与完整度，不打分。点击卡片进入详情。</p>
    </div>
    <div class="page-head-actions">
      <el-button type="primary" @click="createOpen = true">
        <Plus :size="15"/> 创建智能批阅
      </el-button>
    </div>
  </div>

  <section class="panel mb-5" style="border-color:var(--accent-border);background:linear-gradient(120deg,var(--accent-soft),#f7fdfc)">
    <div class="panel-head">
      <div><h3><Bot :size="16"/> 智能批阅怎么判</h3><p>三个模型各自独立解题、判定并标注知识点；初评判定一致即采纳，不一致由模型 3 以独立解答比对仲裁，三模型仍互不一致交教师判定</p></div>
      <span class="chip teal">只判对错 · 不打分</span>
    </div>
    <div class="grid-3">
      <div class="hint-box teal"><b>客观题</b><br/>选择、填空、判断、口算：与 AI 解答一致判「正确」，不一致判「错误」；等价写法（0.5 与 1/2）视为一致；多空、多小问半对半错判「部分正确」。</div>
      <div class="hint-box teal"><b>主观题</b><br/>解答、证明、简答、作文：要点齐全且推理正确判「正确」；思路对但要点缺失、过程不完整判「部分正确」；核心错误判「错误」。</div>
      <div class="hint-box teal"><b>知识点雷达</b><br/>每题标注知识点，按对错折算掌握率，生成学生个人与班级雷达图，并给出教学意见。</div>
    </div>
    <p class="muted mt-4">与作业 / 试卷批改的区别：后者只将学生答案与教师参考答案比较给分；智能批阅拿到的是「题目 + 学生作答」，由 AI 自行解题后判定，因此不需要参考答案。</p>
  </section>

  <FormCardModal v-model="createOpen" title="创建智能批阅" subtitle="创建后进入详情页上传答卷，AI 会自动提取题目" width="760px">
    <div class="form-grid cols-4">
      <label class="field">批阅名称<el-input v-model="form.title" placeholder="例如：第三单元口算与简答"/></label>
      <label class="field">所属班级<el-select v-model="form.class_id" clearable placeholder="选择班级"><el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/></el-select></label>
      <label class="field">学科<el-select v-model="form.subject"><el-option v-for="s in SUBJECTS" :key="s" :label="s" :value="s"/></el-select></label>
      <label class="field">文字识别（OCR）<el-switch v-model="form.ocr_enabled"/></label>
    </div>
    <template #footer>
      <el-button @click="createOpen = false">取消</el-button>
      <el-button type="primary" :loading="busy === 'create'" @click="create"><Plus :size="16"/> 创建并进入详情</el-button>
    </template>
  </FormCardModal>

  <div class="card-grid">
    <EntityCard v-for="a in cards" :key="a.id" tone="teal" :title="a.title" :subtitle="`${a.subject} · 创建于 ${a.created_at.slice(0, 10)}`"
                :chips="a.chips" :stats="a.stats" :progress="a.progress" :to="`/smart/${a.id}`">
      <template #actions>
        <el-button link type="primary" :disabled="batchState.running || !a.file_count" @click="batch(a)"><Sparkles :size="13"/> 一键批阅</el-button>
        <el-button link type="danger" :loading="busy === 'del-' + a.id" @click="remove(a)"><Trash2 :size="13"/> 删除</el-button>
      </template>
    </EntityCard>
  </div>
  <EmptyState v-if="!cards.length" :icon="ScanText" title="还没有智能批阅" text="创建后上传答卷，AI 会自动提取题目并判断对错。">
    <el-button type="primary" plain @click="createOpen = true"><Plus :size="14"/> 创建智能批阅</el-button>
  </EmptyState>
</template>