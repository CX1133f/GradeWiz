<script setup>
import { computed } from 'vue'
import { Lightbulb, TriangleAlert, CircleCheck, Info } from 'lucide-vue-next'
import BarList from './BarList.vue'
import RadarChart from './RadarChart.vue'
import { fmtRate, levelType } from '../stores/app'

const props = defineProps({
  analysis: { type: Object, default: null },
  showStudents: { type: Boolean, default: true },
  showInsights: { type: Boolean, default: true },
  showMetrics: { type: Boolean, default: true },
})
const ICONS = { ok: CircleCheck, warn: TriangleAlert, danger: TriangleAlert, info: Info }
const stats = computed(() => props.analysis?.stats || {})
const smart = computed(() => props.analysis?.assignment?.grading_mode === 'smart' || props.analysis?.exam?.grading_mode === 'smart')
const questionRows = computed(() => props.analysis?.questions || [])
const knowledgeRows = computed(() => (props.analysis?.knowledge || []).map(k => ({
  label: k.name, value: k.rate ?? 0, rate: k.rate, display: `${k.rate ?? '—'}% · ${k.level}`,
})))
const distributionRows = computed(() => {
  const dist = props.analysis?.distribution
  if (!dist) return []
  return dist.buckets.map((label, i) => ({ label, value: dist.counts[i], display: `${dist.counts[i]} 份` }))
})
// 知识点概览：填在卡片底栏，避免并排时下半张卡空着
const knowledgeSummary = computed(() => {
  const list = props.analysis?.knowledge || []
  if (!list.length) return ''
  const rates = list.map(k => Number(k.rate)).filter(r => Number.isFinite(r))
  if (!rates.length) return `${list.length} 个知识点`
  const avg = Math.round(rates.reduce((a, b) => a + b, 0) / rates.length * 10) / 10
  const min = Math.min(...rates)
  const minName = list.find(k => Number(k.rate) === min)?.name || ''
  return `${list.length} 个知识点 · 平均 ${avg}% · 最低 ${min}%${minName ? '（' + minName + '）' : ''}`
})
</script>

<template>
  <div v-if="analysis">
    <div v-if="showMetrics" class="metrics mb-5">
      <div class="metric"><span>答卷</span><strong>{{ stats.submissions ?? 0 }}<small>份</small></strong></div>
      <div class="metric"><span>已确认</span><strong>{{ stats.confirmed ?? 0 }}<small>份</small></strong></div>
      <div class="metric"><span>{{ smart ? '平均正确率' : '平均得分率' }}</span><strong>{{ fmtRate(smart ? stats.accuracy : stats.average_rate) }}</strong></div>
      <div class="metric"><span>平均掌握率</span><strong>{{ fmtRate(stats.mastery) }}</strong></div>
      <div class="metric"><span>异常题</span><strong>{{ stats.anomaly_items ?? 0 }}<small>道</small></strong></div>
    </div>

    <section class="panel tint mb-4">
      <div class="panel-head">
        <div><h4>逐题统计</h4><p>平均分、得分率与对错分布；得分率低于 60% 的题建议优先讲评</p></div>
        <span class="chip info">{{ questionRows.length }} 道题</span>
      </div>
      <el-table :data="questionRows" size="small" max-height="360" empty-text="暂无逐题数据">
        <el-table-column label="题号" width="72">
          <template #default="s"><b class="num">{{ s.row.question_no }}</b></template>
        </el-table-column>
        <el-table-column label="知识点" min-width="130" show-overflow-tooltip>
          <template #default="s">{{ s.row.knowledge_point }}</template>
        </el-table-column>
        <el-table-column label="题型" width="80">
          <template #default="s"><span class="chip" :class="s.row.question_type === 'subjective' ? 'teal' : 'info'">{{ s.row.question_type === 'subjective' ? '主观' : '客观' }}</span></template>
        </el-table-column>
        <el-table-column label="满分" width="68">
          <template #default="s"><span class="num">{{ s.row.max_score || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="平均分" width="82">
          <template #default="s"><span class="num cell-main">{{ s.row.average_score ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="得分率" width="94">
          <template #default="s"><span class="rate-cell" :class="levelType(s.row.score_rate)">{{ fmtRate(s.row.score_rate) }}</span></template>
        </el-table-column>
        <el-table-column label="对 / 部分 / 错" width="118">
          <template #default="s">
            <span class="num" style="color:var(--success)">{{ s.row.correct }}</span> /
            <span class="num" style="color:var(--warning)">{{ s.row.partial }}</span> /
            <span class="num" style="color:var(--danger)">{{ s.row.wrong }}</span>
          </template>
        </el-table-column>
        <el-table-column label="异常" width="66">
          <template #default="s"><span v-if="s.row.anomaly" class="chip danger">{{ s.row.anomaly }}</span><span v-else class="muted">—</span></template>
        </el-table-column>
        <el-table-column label="常见错误" min-width="120" show-overflow-tooltip>
          <template #default="s">{{ s.row.top_error || '—' }}</template>
        </el-table-column>
      </el-table>
    </section>

    <div class="grid-2 mb-4">
      <section class="panel tint stretch-col">
        <div class="panel-head"><h4>知识点掌握</h4><span class="muted">按掌握率升序</span></div>
        <BarList v-if="knowledgeRows.length" :rows="knowledgeRows" :max="100" wide/>
        <div v-else class="empty-hint">暂无知识点数据。</div>
        <div v-if="knowledgeSummary" class="panel-foot">{{ knowledgeSummary }}</div>
      </section>
      <section class="panel tint">
        <div class="panel-head"><h4>知识点雷达</h4><span class="muted">全班平均</span></div>
        <RadarChart :points="analysis.radar || []" label="全班" :size="230"/>
      </section>
    </div>

    <div class="grid-2 mb-4">
      <section class="panel tint">
        <div class="panel-head"><h4>成绩分布</h4><span class="muted">按得分率区间</span></div>
        <BarList v-if="distributionRows.length" :rows="distributionRows"/>
        <div v-else class="empty-hint">确认成绩后生成分布。</div>
      </section>
      <section class="panel tint">
        <div class="panel-head"><h4>错误类型</h4><span class="chip danger">{{ analysis.error_total || 0 }} 处</span></div>
        <BarList v-if="analysis.errors?.length" :rows="analysis.errors.map(e => ({ label: e.label, value: e.count, display: `${e.count} 处`, tone: 'danger' }))"/>
        <div v-else class="empty-hint">暂无错误数据。</div>
      </section>
    </div>

    <section v-if="showStudents && analysis.score_rows?.length" class="panel tint mb-4">
      <div class="panel-head"><h4>答卷明细</h4><span class="muted">{{ analysis.score_rows.length }} 份答卷</span></div>
      <el-table :data="analysis.score_rows" size="small" max-height="380">
        <el-table-column label="学生" min-width="110" fixed>
          <template #default="s">
            <div class="cell-main">{{ s.row.student_name }}</div>
            <div class="cell-sub">{{ s.row.student_no || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="得分" width="86">
          <template #default="s"><span class="num cell-main">{{ s.row.score ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="得分率" width="86">
          <template #default="s"><span class="rate-cell" :class="levelType(s.row.score_rate)">{{ fmtRate(s.row.score_rate) }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="86">
          <template #default="s"><span class="chip" :class="s.row.confirmed ? 'ok' : 'warn'">{{ s.row.confirmed ? '已确认' : '待复核' }}</span></template>
        </el-table-column>
        <el-table-column v-for="(no, i) in analysis.question_nos" :key="no" :label="`第${no}题`" width="78" align="center">
          <template #default="s">{{ s.row.question_scores[i] }}</template>
        </el-table-column>
        <el-table-column prop="errors" label="错误类型" min-width="140" show-overflow-tooltip/>
      </el-table>
    </section>

    <section v-if="showInsights && analysis.insights?.length" class="panel tint">
      <div class="panel-head"><h4><Lightbulb :size="15"/> 教学意见</h4><span class="muted">基于本次批改统计</span></div>
      <div class="insight-list">
        <div v-for="(tip, i) in analysis.insights" :key="i" class="insight" :class="tip.kind">
          <component :is="ICONS[tip.kind] || Info" :size="15"/><span>{{ tip.text }}</span>
        </div>
      </div>
    </section>
  </div>
</template>