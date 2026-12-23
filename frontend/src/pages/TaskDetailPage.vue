<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, Play, RefreshCw, Trash2, Wand2, CircleCheck, TriangleAlert, UserRound, Download } from 'lucide-vue-next'
import api from '../api'
import { useSmartBack } from '../smartBack'
import PaperViewer from '../components/PaperViewer.vue'
import GradingProgress from '../components/GradingProgress.vue'
import RadarChart from '../components/RadarChart.vue'
import BarList from '../components/BarList.vue'
import {
  loadAll, MODE_LABELS, VERDICT_LABELS, VERDICT_CREDIT, DECISION_LABELS, DECISION_TYPES,
  fmtRate, fmtScore, levelType, levelLabel,
} from '../stores/app'

const route = useRoute()
const router = useRouter()
const goBack = useSmartBack('/tasks')
const taskId = computed(() => Number(route.params.id))
const detail = ref(null)
const loading = ref(false)
const running = ref(false)
const confirming = ref(false)
const activeNo = ref('')
const reviewItems = ref([])
const comment = ref('')
const studentId = ref(null)
const progress = ref({})
let timer = null

const smart = computed(() => detail.value?.assignment?.grading_mode === 'smart')
const items = computed(() => detail.value?.result?.items || [])
const consensus = computed(() => detail.value?.result?.consensus || {})
const processing = computed(() => detail.value?.status === 'processing')
const anomalyNos = computed(() => reviewItems.value
  .filter(i => i.needs_manual && (smart.value ? !i.teacher_verdict : i.teacher_score == null))
  .map(i => String(i.question_no)))
const teacherTotal = computed(() => {
  if (smart.value) return null
  const scores = reviewItems.value.map(i => i.teacher_score ?? i.suggested_score).filter(s => s != null)
  return scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) * 100) / 100 : null
})
const verdictStats = computed(() => {
  const counts = { correct: 0, partial: 0, wrong: 0, unclear: 0 }
  for (const i of reviewItems.value) counts[i.teacher_verdict || i.verdict || 'unclear']++
  return counts
})
const knowledgeRows = computed(() => {
  const map = {}
  for (const i of reviewItems.value) {
    const name = (i.knowledge_point || '未标注知识点').trim() || '未标注知识点'
    const verdict = i.teacher_verdict || i.verdict || 'unclear'
    const full = Number(i.max_score) || 0
    const score = i.teacher_score ?? i.suggested_score
    const rate = full > 0 && score != null ? Math.max(0, Math.min(1, score / full)) : VERDICT_CREDIT[verdict]
    const entry = map[name] || (map[name] = { name, earned: 0, weight: 0, questions: 0, correct: 0, partial: 0, wrong: 0, pending: 0 })
    entry.questions++
    if (verdict === 'correct') entry.correct++
    else if (verdict === 'partial') entry.partial++
    else if (verdict === 'wrong') entry.wrong++
    else entry.pending++
    if (rate != null) { entry.earned += rate * (full || 1); entry.weight += full || 1 }
  }
  return Object.values(map).map(e => {
    const rate = e.weight ? Math.round(e.earned / e.weight * 1000) / 10 : null
    return { ...e, rate, level: levelLabel(rate) }
  })
    .sort((a, b) => (a.rate ?? 101) - (b.rate ?? 101) || a.name.localeCompare(b.name))
})
const knowledgeBars = computed(() => knowledgeRows.value.map(k => ({
  label: k.name, value: k.rate ?? 0, rate: k.rate, display: `${k.rate ?? '—'}% · ${k.level}`,
})))
const analysisLink = computed(() => {
  const a = detail.value?.assignment
  if (!a) return ''
  if (a.exam_id) return `/exams/${a.exam_id}`
  return a.grading_mode === 'smart' ? `/smart/${a.id}` : `/homework/${a.id}`
})
const failureHint = computed(() => {
  const msg = String(detail.value?.error || '')
  if (/API\s*请求失败|LLMError|密钥|鉴权|超时|timeout|连接/i.test(msg)) {
    return '检查「API 设置」中的模型与密钥后重试；也可切换其他厂商模型。'
  }
  if (/参考答案|评分细则/.test(msg)) {
    return '请在作业 / 考试详情页的「设置」上传参考答案 / 评分细则，或在「题目与切块」为每道题填写参考答案后重新批阅。'
  }
  return ''
})

async function load() {
  loading.value = true
  try {
    const { data } = await api.get(`/grading/tasks/${taskId.value}`, { silent: true })
    detail.value = data
    progress.value = data.progress_detail || {}
    if (!reviewItems.value.length || !processing.value) {
      // 用最终结果覆盖，但保留批阅中教师已填写的改分 / 改判
      const prev = new Map(reviewItems.value.map(i => [String(i.question_no), i]))
      reviewItems.value = (data.result?.items || []).map(i => {
        const old = prev.get(String(i.question_no)); const item = { ...i }
        if (old?.teacher_score != null) item.teacher_score = old.teacher_score
        if (old?.teacher_verdict) item.teacher_verdict = old.teacher_verdict
        return item
      })
      comment.value = data.teacher_comment || ''
      studentId.value = data.student_id
    }
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}

async function poll() {
  if (!processing.value) return
  try {
    const { data } = await api.get(`/grading/tasks/${taskId.value}/progress`, { silent: true })
    progress.value = data
    if (data.status !== 'processing') { await load(); await loadAll(); return }
    mergePartial(data.items)
  } catch { /* 下一轮重试 */ }
}

// 批阅中的逐题实时结果：按题号并入复核列表，保留教师已填写的改分 / 改判
function mergePartial(list) {
  if (!Array.isArray(list) || !list.length) return
  const byNo = new Map(reviewItems.value.map(i => [String(i.question_no), i]))
  for (const raw of list) {
    const no = String(raw.question_no)
    const item = { ...raw }
    const prev = byNo.get(no)
    if (prev?.teacher_score != null) item.teacher_score = prev.teacher_score
    if (prev?.teacher_verdict) item.teacher_verdict = prev.teacher_verdict
    byNo.set(no, item)
  }
  reviewItems.value = [...byNo.values()]
    .sort((a, b) => String(a.question_no).localeCompare(String(b.question_no), 'zh', { numeric: true }))
}

onMounted(async () => { await load(); timer = setInterval(poll, 1200) })
onBeforeUnmount(() => clearInterval(timer))
watch(taskId, async () => { reviewItems.value = []; await load() })

async function run() {
  running.value = true
  try {
    await api.post(`/grading/tasks/${taskId.value}/run`)
    ElMessage.success('批阅已启动')
    await load()
  } catch { /* 拦截器已提示 */ } finally { running.value = false }
}
async function cancel() {
  try { await api.post(`/grading/tasks/${taskId.value}/cancel`) } catch { /* 拦截器已提示 */ }
  await load()
}
async function remove() {
  try { await ElMessageBox.confirm('删除该批阅任务？答卷文件会保留，可重新发起批阅。', '删除任务', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  try {
    await api.delete(`/grading/tasks/${taskId.value}`)
    await loadAll()
    goBack()
    ElMessage.success('任务已删除')
  } catch { /* 拦截器已提示 */ }
}
function adopt() {
  let n = 0
  for (const item of reviewItems.value) {
    if (item.needs_manual) continue
    if (smart.value) {
      if (item.verdict && item.verdict !== 'unclear') { item.teacher_verdict = item.verdict; n++ }
    } else if (item.suggested_score != null) { item.teacher_score = item.suggested_score; n++ }
  }
  ElMessage[n ? 'success' : 'info'](n ? `已采纳 ${n} 道题的 AI 建议，请核对后确认` : '没有可采纳的建议；异常题请手动评分/判定')
}
async function confirm() {
  if (anomalyNos.value.length) {
    ElMessage.warning(`异常题 ${anomalyNos.value.join('、')} 必须先手动${smart.value ? '判定' : '评分'}才能确认`)
    return
  }
  confirming.value = true
  try {
    const payload = {
      confirm: true,
      teacher_comment: comment.value,
      score: smart.value ? null : teacherTotal.value,
      items: reviewItems.value.map(i => ({
        question_no: String(i.question_no),
        score: smart.value ? null : (i.teacher_score ?? i.suggested_score ?? null),
        verdict: i.teacher_verdict || i.verdict || null,
      })),
    }
    const { data } = await api.post(`/grading/tasks/${taskId.value}/review`, payload)
    ElMessage.success(smart.value ? '判定已确认' : `成绩已确认：${data.score} 分`)
    reviewItems.value = []
    await Promise.all([load(), loadAll()])
  } catch { /* 拦截器已提示 */ } finally { confirming.value = false }
}
async function bindStudent() {
  try {
    await api.put(`/grading/tasks/${taskId.value}/student`, { student_id: studentId.value })
    ElMessage.success(studentId.value ? '已绑定学生档案' : '已解除学生绑定')
    await load()
  } catch { /* 拦截器已提示 */ }
}
async function exportScores() {
  try {
    const { data } = await api.get(`/assignments/${detail.value.assignment.id}/export`, { responseType: 'blob' })
    const url = URL.createObjectURL(data)
    const link = document.createElement('a')
    link.href = url
    link.download = `${detail.value.assignment.title}-成绩单.csv`
    link.click()
    URL.revokeObjectURL(url)
  } catch { /* 拦截器已提示 */ }
}
const verdictTone = v => ({ correct: 'ok', partial: 'warn', wrong: 'danger', unclear: 'danger' })[v] || 'info'
const itemVerdict = i => i.teacher_verdict || i.verdict || 'unclear'
const itemScore = i => i.teacher_score ?? i.suggested_score
</script>

<template>
  <div v-loading="loading && !detail">
    <template v-if="detail">
      <div class="page-head">
        <div class="page-head-main">
          <div class="row mb-3">
            <el-button size="small" @click="goBack"><ArrowLeft :size="14"/> 返回</el-button>
            <span class="chip" :class="detail.grading_mode === 'smart' ? 'teal' : 'primary'">{{ MODE_LABELS[detail.grading_mode] }}</span>
            <span v-if="detail.result?.is_demo" class="chip warn">演示数据</span>
          </div>
          <h1 class="page-title">任务 #{{ detail.id }} · {{ detail.student_name || '未识别学生' }}</h1>
          <p class="page-desc">{{ detail.assignment_title }} · {{ detail.file_name || '无答卷文件' }} · {{ detail.subject }}</p>
        </div>
        <div class="page-head-actions">
          <el-button v-if="!processing" type="primary" :loading="running" :disabled="detail.confirmed" @click="run"><Play :size="15"/> {{ detail.item_count ? '重新批阅' : '启动批阅' }}</el-button>
          <el-button v-else type="warning" plain @click="cancel">取消批阅</el-button>
          <el-button :loading="loading" @click="load"><RefreshCw :size="15"/> 刷新</el-button>
          <el-button link type="danger" :disabled="processing" @click="remove"><Trash2 :size="15"/> 删除</el-button>
        </div>
      </div>

      <el-alert v-if="detail.status === 'failed'" class="mb-5" type="error" :closable="false" show-icon
                :title="`批阅失败：${detail.error || '未知错误'}`" :description="failureHint" :show-description="!!failureHint"/>

      <GradingProgress v-if="processing" class="mb-5" :detail="progress" :status="detail.status"/>

      <section v-if="!processing && !detail.item_count && !reviewItems.length && detail.status !== 'failed'" class="panel mb-5">
        <div class="panel-head">
          <div><h3>原卷预览</h3><p>启动批阅后，这里会实时显示进度并叠加三模型批阅痕迹。</p></div>
          <el-button type="primary" :loading="running" @click="run"><Play :size="15"/> 启动批阅</el-button>
        </div>
        <PaperViewer v-if="detail.pages?.length" :pages="detail.pages" :items="[]" :smart="smart"/>
        <p v-else class="empty-hint">该任务没有可显示的原卷文件，请在作业详情重新上传答卷。</p>
      </section>

      <template v-if="detail.item_count || reviewItems.length">
        <div v-if="!processing" class="metrics mb-5">
          <div class="metric"><span>{{ smart ? 'AI 正确率' : 'AI 建议总分' }}</span>
            <strong>{{ smart ? fmtRate(detail.result.accuracy) : fmtScore(detail.result.score, detail.max_score) }}</strong></div>
          <div class="metric"><span>掌握率</span><strong>{{ fmtRate(detail.mastery) }}</strong></div>
          <div class="metric"><span>{{ smart ? '教师确认' : '教师确认分' }}</span>
            <strong>{{ smart ? (detail.confirmed ? '已确认' : '待确认') : (detail.confirmed ? detail.score : teacherTotal ?? '待填写') }}</strong></div>
          <div class="metric"><span>三模型共识</span>
            <strong>{{ consensus.agreement || 0 }}<small>一致 / {{ consensus.arbitrated || 0 }} 仲裁 / {{ consensus.anomaly || 0 }} 异常</small></strong></div>
        </div>

        <div v-if="anomalyNos.length" class="hint-box danger mb-4">
          <TriangleAlert :size="14" style="vertical-align:-2px"/>
          第 {{ anomalyNos.join('、') }} 题三模型未达成共识，必须由教师手动{{ smart ? '判定' : '评分' }}后才能确认成绩。
        </div>

        <div class="paper-layout">
          <section class="panel">
            <div class="panel-head">
              <div><h3>原卷批阅痕迹</h3><p>红框为错误 / 待判定，绿框为正确，橙框为部分正确</p></div>
            </div>
            <PaperViewer :pages="detail.pages" :items="reviewItems" :active-no="activeNo" :smart="smart" @select="activeNo = $event"/>
          </section>

          <section class="panel">
            <div class="panel-head">
              <div><h3>逐题复核</h3><p>{{ processing ? `批阅中，已完成 ${reviewItems.length} 题，随批随出` : (smart ? '核对 AI 解答与判定，必要时改判' : '核对原卷后填写教师分') }}</p></div>
              <span class="chip" :class="detail.confirmed ? 'ok' : 'warn'">{{ detail.confirmed ? '已确认' : '待复核' }}</span>
            </div>
            <div class="q-list">
              <div v-for="item in reviewItems" :key="item.question_no" class="q-card"
                   :class="[itemVerdict(item), { active: activeNo === String(item.question_no), anomaly: item.needs_manual }]"
                   @click="activeNo = String(item.question_no)">
                <div class="q-head">
                  <span class="q-no">第 {{ item.question_no }} 题</span>
                  <span class="chip" :class="verdictTone(itemVerdict(item))">{{ VERDICT_LABELS[itemVerdict(item)] }}</span>
                  <span class="chip" :class="DECISION_TYPES[item.decision] || 'info'">{{ DECISION_LABELS[item.decision] || '待判定' }}</span>
                  <span v-if="item.knowledge_point" class="chip info">{{ item.knowledge_point }}</span>
                  <span v-if="item.question_type === 'subjective'" class="chip teal">主观题</span>
                  <span class="q-score">{{ smart ? (item.completeness === 'complete' ? '完整' : item.completeness === 'partial' ? '不完整' : '') : `${itemScore(item) ?? '待评'} / ${item.max_score}` }}</span>
                </div>
                <div class="q-body">
                  <div v-if="item.question" class="q-line"><span class="k">题目</span><span>{{ item.question }}</span></div>
                  <div class="q-line"><span class="k">学生作答</span><span>{{ item.student_answer || '未能识别' }}</span></div>
                  <div v-if="item.ai_answer" class="q-line"><span class="k">AI 解答</span><span>{{ item.ai_answer }}</span></div>
                  <div v-if="item.reference_answer" class="q-line"><span class="k">参考答案</span><span>{{ item.reference_answer }}</span></div>
                  <div v-if="item.error_type" class="q-line"><span class="k">错误类型</span><span>{{ item.error_type }}</span></div>
                  <p class="q-reason">{{ item.decision_reason || item.reason }}</p>
                  <div class="q-models">
                    <template v-if="smart">
                      <small>模型1 {{ VERDICT_LABELS[item.verdicts?.model1] || '—' }}</small>
                      <small>模型2 {{ VERDICT_LABELS[item.verdicts?.model2] || '—' }}</small>
                      <small>模型3 {{ VERDICT_LABELS[item.verdicts?.model3] || '未判定' }}</small>
                    </template>
                    <template v-else>
                      <small>模型1 {{ item.scores?.model1 ?? '—' }}</small>
                      <small>模型2 {{ item.scores?.model2 ?? '—' }}</small>
                      <small>模型3 {{ item.scores?.model3 ?? '未评分' }}</small>
                      <small>阈值 {{ item.threshold ?? '—' }}</small>
                    </template>
                    <small v-if="item.confidence === 'low'" style="color:var(--danger)">低置信度</small>
                  </div>
                </div>
                <div class="q-edit" @click.stop>
                  <template v-if="smart">
                    <label>教师判定</label>
                    <el-radio-group v-model="item.teacher_verdict" size="small" :aria-label="`第${item.question_no}题教师判定`">
                      <el-radio-button value="correct">正确</el-radio-button>
                      <el-radio-button value="partial">部分</el-radio-button>
                      <el-radio-button value="wrong">错误</el-radio-button>
                    </el-radio-group>
                  </template>
                  <template v-else>
                    <label>教师评分</label>
                    <el-input-number v-model="item.teacher_score" :min="0" :max="item.max_score" :precision="2" size="small"
                                     :aria-label="`第${item.question_no}题教师评分`"/>
                    <span class="muted">满分 {{ item.max_score }}</span>
                  </template>
                  <span v-if="item.needs_manual" class="chip danger">异常 · 必须人工</span>
                </div>
              </div>
            </div>
          </section>
        </div>

        <section class="panel mt-5">
          <div class="panel-head">
            <div>
              <h3>知识点掌握（本份）</h3>
              <p>{{ smart ? '智能批阅按对错折算掌握率：正确=1 / 部分正确=0.5 / 错误=0；待人工判定的题不计入' : '按得分率折算掌握率；改判或改分后实时更新' }}</p>
            </div>
            <div class="panel-tools">
              <span class="chip info">{{ knowledgeRows.length }} 个知识点</span>
              <el-button size="small" plain :disabled="!analysisLink" @click="router.push(`${analysisLink}?tab=analysis`)">整份学情分析</el-button>
            </div>
          </div>
          <div v-if="knowledgeRows.length" class="grid-2">
            <BarList :rows="knowledgeBars" :max="100" wide/>
            <RadarChart :points="knowledgeRows" label="本份答卷" :size="260"/>
          </div>
          <p v-else class="empty-hint">这道题还没有知识点标注；在「题目与切块」补充知识点后重新批阅即可生成雷达。</p>
        </section>

        <section class="panel mt-5">
          <div class="panel-head">
            <div><h3>确认与归档</h3><p>确认后成绩生效，并计入班级学情与知识点分析。</p></div>
            <div class="panel-tools">
              <el-button :disabled="detail.confirmed || processing" @click="adopt"><Wand2 :size="15"/> 一键采纳 AI 建议</el-button>
              <el-button type="primary" :loading="confirming" :disabled="detail.confirmed || processing" @click="confirm"><CircleCheck :size="15"/> {{ smart ? '确认判定' : '确认成绩' }}</el-button>
            </div>
          </div>
          <div class="form-grid">
            <label class="field">学生档案
              <div class="row" style="gap:8px">
                <el-select v-model="studentId" clearable filterable placeholder="未绑定" style="flex:1" aria-label="绑定学生">
                  <el-option v-for="s in detail.roster" :key="s.id" :label="`${s.name}${s.student_no ? ' · ' + s.student_no : ''}`" :value="s.id"/>
                </el-select>
                <el-button @click="bindStudent"><UserRound :size="14"/> 绑定</el-button>
              </div>
            </label>
            <label class="field">教师评语
              <el-input v-model="comment" type="textarea" :rows="2" maxlength="2000" show-word-limit placeholder="例如：第2题分数加法需巩固，已课堂讲评。"/>
            </label>
          </div>
          <div class="row mt-4">
            <span v-if="!smart" class="chip primary">合计 {{ teacherTotal ?? '—' }} / {{ detail.max_score }}</span>
            <span class="chip ok">正确 {{ verdictStats.correct }}</span>
            <span class="chip warn">部分 {{ verdictStats.partial }}</span>
            <span class="chip danger">错误 {{ verdictStats.wrong }}</span>
            <span class="chip info">待判定 {{ verdictStats.unclear }}</span>
            <span class="spacer"></span>
            <el-button link type="primary" @click="exportScores"><Download :size="14"/> 导出该作业成绩单</el-button>
          </div>
        </section>
      </template>

    </template>
  </div>
</template>