<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { GraduationCap, ArrowRight, TriangleAlert } from 'lucide-vue-next'
import api from '../api'
import DetailHeader from '../components/DetailHeader.vue'
import RadarChart from '../components/RadarChart.vue'
import BarList from '../components/BarList.vue'
import EmptyState from '../components/EmptyState.vue'
import { levelType, fmtRate, fmtScore, VERDICT_LABELS } from '../stores/app'

const route = useRoute()
const router = useRouter()
const classId = computed(() => Number(route.params.id))
const studentId = computed(() => Number(route.params.sid))
const profile = ref(null)
const loading = ref(false)
const expanded = ref(null)

const knowledgeRows = computed(() => (profile.value?.knowledge || []).map(k => ({
  label: k.name, value: k.rate ?? 0, rate: k.rate, display: `${k.rate ?? '—'}% · ${k.level}`,
})))

async function load() {
  loading.value = true
  profile.value = null
  try {
    const { data } = await api.get(`/classes/${classId.value}/students/${studentId.value}/profile`, { silent: true })
    profile.value = data
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
onMounted(load)
watch([classId, studentId], load)
</script>

<template>
  <div v-loading="loading && !profile">
    <template v-if="profile">
      <DetailHeader :back="`/classes/${classId}`" :title="profile.student.name"
                    :subtitle="`${profile.student.student_no || '无学号'} · ${profile.class_name}`"
                    :chips="[{ text: profile.stats.level, tone: levelType(profile.stats.average_rate) }, { text: `平均掌握率 ${fmtRate(profile.stats.average_rate)}`, tone: 'teal' }]">
        <template #actions>
          <el-button type="primary" @click="router.push(`/tasks?class=${classId}`)"><GraduationCap :size="15"/> 相关批阅任务</el-button>
        </template>
      </DetailHeader>

      <div class="metrics mb-5">
        <div class="metric"><span>批阅次数</span><strong>{{ profile.stats.task_count }}</strong></div>
        <div class="metric"><span>已确认</span><strong>{{ profile.stats.confirmed }}</strong></div>
        <div class="metric"><span>平均掌握率</span><strong>{{ fmtRate(profile.stats.average_rate) }}</strong></div>
        <div class="metric"><span>异常题</span><strong>{{ profile.stats.anomaly_items }}</strong></div>
      </div>

      <div class="grid-2 mb-5">
        <section class="panel">
          <div class="panel-head"><div><h3>知识点掌握雷达</h3><p>对照班级平均，缺口即薄弱点</p></div></div>
          <RadarChart :points="profile.radar" :compare="profile.class_knowledge" label="该生" compare-label="班级" :size="300"/>
          <div v-if="profile.weakest.length" class="hint-box warn mt-4">
            <TriangleAlert :size="14" style="vertical-align:-2px"/>
            待巩固知识点：{{ profile.weakest.join('、') }}。建议布置针对性巩固题并在下节课前复查。
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>知识点明细</h3><p>按掌握率升序</p></div></div>
          <BarList v-if="knowledgeRows.length" :rows="knowledgeRows" :max="100" wide/>
          <EmptyState v-else :icon="GraduationCap" title="暂无知识点数据" text="完成批阅后自动生成。"/>
        </section>
      </div>

      <section class="panel">
        <div class="panel-head"><div><h3>历次批阅</h3><p>点击展开查看逐题作答与判定</p></div><span class="chip info">{{ profile.history.length }} 次</span></div>
        <EmptyState v-if="!profile.history.length" :icon="GraduationCap" title="还没有批阅记录" text="上传答卷并完成批阅后，成绩会归集到这里。"/>
        <div v-for="h in profile.history" :key="h.task_id" class="list-row" style="align-items:flex-start">
          <div class="row-icon"><GraduationCap :size="16"/></div>
          <div class="row-main">
            <b>{{ h.title }}</b>
            <small>{{ h.date }} · {{ h.grading_mode === 'smart' ? '智能批阅' : h.grading_mode === 'region' ? '切块批改' : '整卷批改' }}
              · {{ h.score == null ? `正确率 ${fmtRate(h.accuracy)}` : fmtScore(h.score, h.max_score) }}</small>
            <div v-if="expanded === h.task_id" class="mt-3">
              <el-table :data="h.questions" size="small">
                <el-table-column label="题号" width="70"><template #default="s"><b class="num">{{ s.row.question_no }}</b></template></el-table-column>
                <el-table-column label="知识点" min-width="130"><template #default="s">{{ s.row.knowledge_point }}</template></el-table-column>
                <el-table-column label="得分" width="90"><template #default="s"><span class="num">{{ s.row.score ?? '—' }} / {{ s.row.max_score || '—' }}</span></template></el-table-column>
                <el-table-column label="判定" width="100"><template #default="s"><span class="chip" :class="levelType(s.row.verdict === 'correct' ? 100 : s.row.verdict === 'partial' ? 70 : 0)">{{ VERDICT_LABELS[s.row.verdict] }}</span></template></el-table-column>
                <el-table-column label="错误类型" min-width="110"><template #default="s">{{ s.row.error_type || '—' }}</template></el-table-column>
              </el-table>
            </div>
          </div>
          <span class="chip" :class="levelType(h.rate)">{{ fmtRate(h.rate) }}</span>
          <el-button link type="primary" @click="expanded = expanded === h.task_id ? null : h.task_id">{{ expanded === h.task_id ? '收起' : '逐题' }}</el-button>
          <el-button link type="primary" @click="router.push(`/tasks/${h.task_id}`)">详情 <ArrowRight :size="13"/></el-button>
        </div>
      </section>
    </template>
    <EmptyState v-else-if="!loading" :icon="GraduationCap" title="未找到该学生" text="它可能已被删除。">
      <el-button type="primary" plain @click="router.push(`/classes/${classId}`)">返回班级</el-button>
    </EmptyState>
  </div>
</template>