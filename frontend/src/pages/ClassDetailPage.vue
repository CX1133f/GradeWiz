<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Users, Plus, Upload, Pencil, Trash2, CircleCheck, GraduationCap, ChartNoAxesCombined, TriangleAlert, ArrowRight } from 'lucide-vue-next'
import api from '../api'
import DetailHeader from '../components/DetailHeader.vue'
import RadarChart from '../components/RadarChart.vue'
import BarList from '../components/BarList.vue'
import EmptyState from '../components/EmptyState.vue'
import FormCardModal from '../components/FormCardModal.vue'
import { busy, levelType, fmtRate, loadAll } from '../stores/app'

const route = useRoute()
const router = useRouter()
const classId = computed(() => Number(route.params.id))
const overview = ref(null)
const students = ref([])
const TAB_VALUES = ['overview', 'students', 'knowledge']
const loading = ref(false)
const tab = ref(TAB_VALUES.includes(route.query.tab) ? route.query.tab : 'overview')
const studentForm = ref({ name: '', student_no: '' })
const editingStudent = ref(null)
const studentCardOpen = ref(false)
const importVisible = ref(false)
const importText = ref('')

const knowledgeRows = computed(() => (overview.value?.knowledge || []).map(k => ({
  label: k.name, value: k.rate ?? 0, rate: k.rate, display: `${k.rate ?? '—'}% · ${k.level}`,
})))
const unbound = computed(() => overview.value?.unbound || [])
const tabs = computed(() => [
  { value: 'overview', label: '学情概览', icon: ChartNoAxesCombined },
  { value: 'students', label: '学生档案', icon: Users, count: students.value.length },
  { value: 'knowledge', label: '知识点分析', icon: GraduationCap },
])

async function load() {
  loading.value = true
  try {
    const [o, s] = await Promise.all([
      api.get(`/classes/${classId.value}/overview`, { silent: true }),
      api.get(`/classes/${classId.value}/students`, { silent: true }),
    ])
    overview.value = o.data
    students.value = s.data
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
onMounted(load)
watch(classId, () => { tab.value = TAB_VALUES.includes(route.query.tab) ? route.query.tab : 'overview'; load() })
watch(tab, value => router.replace({ query: { ...route.query, tab: value === 'overview' ? undefined : value } }))

async function saveStudent() {
  if (!studentForm.value.name.trim()) { ElMessage.warning('请填写学生姓名'); return }
  busy.value = 'student'
  try {
    if (editingStudent.value) {
      await api.put(`/classes/${classId.value}/students/${editingStudent.value}`, studentForm.value)
      ElMessage.success('学生信息已更新')
    } else {
      await api.post(`/classes/${classId.value}/students`, studentForm.value)
      ElMessage.success('学生已添加')
    }
    studentForm.value = { name: '', student_no: '' }
    editingStudent.value = null
    studentCardOpen.value = false
    await Promise.all([load(), loadAll()])
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
function openStudentCard(row = null) {
  editingStudent.value = row ? row.id : null
  studentForm.value = row ? { name: row.name, student_no: row.student_no } : { name: '', student_no: '' }
  studentCardOpen.value = true
}
async function removeStudent(row) {
  try { await ElMessageBox.confirm(`删除学生「${row.name}」？其批阅记录会保留但解除绑定。`, '删除学生', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  try {
    await api.delete(`/classes/${classId.value}/students/${row.id}`)
    await Promise.all([load(), loadAll()])
    ElMessage.success('学生已删除')
  } catch { /* 拦截器已提示 */ }
}
async function doImport() {
  if (!importText.value.trim()) { ElMessage.warning('请先粘贴名单'); return }
  busy.value = 'import'
  try {
    const { data } = await api.post(`/classes/${classId.value}/students/import`, { text: importText.value })
    ElMessage.success(data.message)
    importVisible.value = false
    importText.value = ''
    await Promise.all([load(), loadAll()])
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
const openProfile = s => router.push(`/classes/${classId.value}/students/${s.id}`)
</script>

<template>
  <div v-loading="loading && !overview">
    <template v-if="overview">
      <DetailHeader back="/classes" :title="overview.class.name" :subtitle="`${overview.class.grade || ''} ${overview.class.subject || ''} · ${overview.class.student_count} 名学生`"
                    :chips="[{ text: `${overview.stats.submissions} 份批阅`, tone: 'primary' }, { text: `平均掌握率 ${fmtRate(overview.stats.mastery)}`, tone: 'teal' }]">
        <template #actions>
          <el-button type="primary" @click="openStudentCard()"><Plus :size="15"/> 添加学生</el-button>
        </template>
      </DetailHeader>

      <div class="subtabs" role="tablist">
        <button v-for="t in tabs" :key="t.value" type="button" role="tab" :aria-selected="tab === t.value"
                :class="{ active: tab === t.value }" @click="tab = t.value">
          <component :is="t.icon" :size="15"/> {{ t.label }}
          <span v-if="t.count != null" class="count">{{ t.count }}</span>
        </button>
      </div>

      <template v-if="tab === 'overview'">
        <div class="metrics mb-5">
          <div class="metric"><span>批阅答卷</span><strong>{{ overview.stats.submissions }}<small>份</small></strong></div>
          <div class="metric"><span>已确认</span><strong>{{ overview.stats.confirmed }}<small>份</small></strong></div>
          <div class="metric"><span>平均得分率</span><strong>{{ fmtRate(overview.stats.average_rate) }}</strong></div>
          <div class="metric"><span>平均掌握率</span><strong>{{ fmtRate(overview.stats.mastery) }}</strong></div>
          <div class="metric"><span>异常题</span><strong>{{ overview.stats.anomaly_items }}<small>道</small></strong></div>
        </div>
        <div v-if="unbound.length" class="hint-box warn mb-5">
          <TriangleAlert :size="14" style="vertical-align:-2px"/>
          有 {{ unbound.length }} 份批阅结果未绑定学生档案（{{ unbound.slice(0, 3).map(u => u.student_name || u.file_name).join('、') }}）。在任务详情中绑定后才会归集到学生画像。
        </div>
        <div class="section-label">学生得分与掌握 · 点击查看画像</div>
        <div class="card-grid">
          <div v-for="s in overview.students" :key="s.id" class="student-card" role="button" tabindex="0"
               @click="openProfile(s)" @keyup.enter="openProfile(s)">
            <div class="avatar" :class="{ teal: (s.average_rate ?? 0) >= 85 }">{{ s.name.slice(0, 1) }}</div>
            <div class="student-meta">
              <b>{{ s.name }}</b>
              <small>{{ s.student_no || '无学号' }} · {{ s.task_count }} 次批阅</small>
              <small v-if="s.weakest.length" style="color:var(--danger)">待巩固：{{ s.weakest.join('、') }}</small>
            </div>
            <div class="col" style="align-items:flex-end;gap:6px">
              <span class="chip" :class="levelType(s.average_rate)">{{ fmtRate(s.average_rate) }}</span>
              <div class="spark" :title="`最近 ${s.trend.length} 次成绩`">
                <i v-for="(t, i) in s.trend.slice(-8)" :key="i" :class="levelType(t.rate)" :style="{ height: Math.max(4, (t.rate ?? 0) / 100 * 26) + 'px' }"></i>
              </div>
            </div>
          </div>
        </div>
        <EmptyState v-if="!overview.students.length" :icon="Users" title="还没有学生档案" text="点击「添加学生」或批量导入学生。">
          <el-button type="primary" plain @click="openStudentCard()"><Plus :size="14"/> 添加学生</el-button>
        </EmptyState>
      </template>

      <section v-else-if="tab === 'students'" class="panel">
        <div class="panel-head">
          <div><h3>学生档案</h3><p>支持单个添加与批量导入；批阅结果按学号 / 姓名 / 文件名自动匹配</p></div>
          <div class="panel-tools">
            <el-button plain @click="importVisible = true"><Upload :size="15"/> 批量导入</el-button>
            <el-button type="primary" @click="openStudentCard()"><Plus :size="15"/> 添加学生</el-button>
          </div>
        </div>
        <el-table :data="students" empty-text="暂无学生档案">
          <el-table-column type="index" label="序号" width="70"/>
          <el-table-column prop="student_no" label="学号" min-width="120"/>
          <el-table-column prop="name" label="姓名" min-width="120"/>
          <el-table-column label="操作" width="230">
            <template #default="s">
              <el-button link type="primary" @click="openProfile(s.row)"><GraduationCap :size="13"/> 学习画像</el-button>
              <el-button link type="primary" @click="openStudentCard(s.row)"><Pencil :size="13"/></el-button>
              <el-button link type="danger" @click="removeStudent(s.row)"><Trash2 :size="13"/></el-button>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <div v-else class="grid-2">
        <section class="panel">
          <div class="panel-head"><div><h3>班级知识点掌握</h3><p>按掌握率升序，低于 60% 建议优先讲评</p></div></div>
          <BarList v-if="knowledgeRows.length" :rows="knowledgeRows" :max="100" wide/>
          <EmptyState v-else :icon="ChartNoAxesCombined" title="暂无知识点数据" text="完成批阅后自动生成。"/>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>知识点雷达</h3><p>全班平均掌握率</p></div></div>
          <RadarChart :points="overview.radar || []" label="全班" :size="280"/>
          <div v-if="overview.knowledge?.length" class="mt-4">
            <div v-for="k in overview.knowledge" :key="k.name" class="list-row">
              <div class="row-main"><b>{{ k.name }}</b><small>{{ k.students }} 名学生 · {{ k.questions }} 道题</small></div>
              <span class="chip ok">掌握 {{ k.mastered }}</span>
              <span class="chip warn">基本 {{ k.basic }}</span>
              <span class="chip danger">待巩固 {{ k.weak }}</span>
            </div>
          </div>
        </section>
      </div>
    </template>
    <EmptyState v-else-if="!loading" :icon="Users" title="未找到该班级" text="它可能已被删除。">
      <el-button type="primary" plain @click="router.push('/classes')">返回列表</el-button>
    </EmptyState>
  </div>

  <FormCardModal v-model="studentCardOpen" :title="editingStudent ? '编辑学生' : '添加学生'"
                 :subtitle="editingStudent ? '修改学生姓名或学号后保存' : '添加后批阅结果将按学号 / 姓名自动归集到学生档案'" width="520px">
    <div class="form-grid">
      <label class="field">学生姓名<el-input v-model="studentForm.name" placeholder="例如：张三" aria-label="学生姓名"/></label>
      <label class="field">学号（可选）<el-input v-model="studentForm.student_no" placeholder="例如：2023001" aria-label="学号"/></label>
    </div>
    <template #footer>
      <el-button @click="studentCardOpen = false; editingStudent = null; studentForm = { name: '', student_no: '' }">取消</el-button>
      <el-button type="primary" :loading="busy === 'student'" @click="saveStudent">
        <component :is="editingStudent ? CircleCheck : Plus" :size="15"/> {{ editingStudent ? '保存修改' : '添加学生' }}
      </el-button>
    </template>
  </FormCardModal>

  <FormCardModal v-model="importVisible" title="批量导入学生" subtitle="支持空格 / 制表符 / 逗号分隔姓名与学号，自动跳过重复" width="560px">
    <el-input v-model="importText" type="textarea" :rows="9"
              placeholder="每行一名学生，例如：&#10;张三 2023001&#10;李四 2023002&#10;或用逗号分隔：王五,2023003"/>
    <template #footer>
      <el-button @click="importVisible = false">取消</el-button>
      <el-button type="primary" :loading="busy === 'import'" @click="doImport"><Upload :size="15"/> 导入</el-button>
    </template>
  </FormCardModal>
</template>