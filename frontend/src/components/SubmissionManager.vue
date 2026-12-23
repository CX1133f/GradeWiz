<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Trash2, ArrowRight, ScanText, RefreshCw, Inbox } from 'lucide-vue-next'
import api from '../api'
import UploadZone from './UploadZone.vue'
import EmptyState from './EmptyState.vue'
import { reloadAssignments, fmtSize, fmtTime, fmtScore, fmtRate, startBatch, batchState } from '../stores/app'

const props = defineProps({
  assignmentId: { type: Number, required: true },
  examId: { type: Number, default: null },
})
const emit = defineEmits(['changed'])
const router = useRouter()
const files = ref([])
const tasks = ref([])
const loading = ref(false)
const busyId = ref('')

async function load() {
  if (!props.assignmentId) return
  loading.value = true
  try {
    const params = props.examId ? { exam_id: props.examId } : { assignment_id: props.assignmentId }
    const [f, t] = await Promise.all([
      api.get(`/assignments/${props.assignmentId}/files`, { silent: true }),
      api.get('/grading/tasks', { params, silent: true }),
    ])
    files.value = f.data
    tasks.value = t.data
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
onMounted(load)
watch(() => props.assignmentId, load)

async function removeFile(row) {
  try { await ElMessageBox.confirm(`删除答卷「${row.original_name}」？其批阅任务${row.confirmed ? '（成绩已确认）' : ''}也会删除，不可恢复。`, '删除答卷', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busyId.value = 'file-' + row.id
  try {
    await api.delete(`/assignments/${props.assignmentId}/files/${row.id}`)
    await Promise.all([load(), reloadAssignments()])
    ElMessage.success('答卷已删除')
    emit('changed')
  } catch { /* 拦截器已提示 */ } finally { busyId.value = '' }
}
async function onUploaded() { await Promise.all([load(), reloadAssignments()]); emit('changed') }
async function batch() {
  try {
    await startBatch(props.examId ? { exam_id: props.examId } : { assignment_id: props.assignmentId })
    router.push(props.examId ? `/tasks?exam=${props.examId}` : `/tasks?assignment=${props.assignmentId}`)
  } catch { /* 拦截器已提示 */ }
}
const FILE_STATUS = { queued: ['待批阅', 'info'], processing: ['批阅中', 'primary'], needs_review: ['待复核', 'warn'], completed: ['已确认', 'ok'], failed: ['失败', 'danger'] }
const fileStatus = row => FILE_STATUS[row.task_status] || ['无任务', 'info']
</script>

<template>
  <div v-loading="loading">
    <section class="panel">
      <div class="panel-head">
        <div><h3>上传答卷</h3><p>一次选择多份，系统自动创建批阅任务并按文件名匹配学生档案</p></div>
        <div class="panel-tools">
          <el-button :disabled="batchState.running || !tasks.length" @click="batch"><ScanText :size="15"/> 批量批阅</el-button>
          <el-button :loading="loading" @click="load"><RefreshCw :size="15"/> 刷新</el-button>
        </div>
      </div>
      <UploadZone :assignment-id="assignmentId" @uploaded="onUploaded"/>
    </section>

    <section class="panel mt-5">
      <div class="panel-head"><div><h3>已上传答卷</h3><p>点击任务进入批阅详情，查看原卷痕迹与三模型评分</p></div><span class="chip info">{{ files.length }} 份</span></div>
      <el-table v-if="files.length" :data="files" size="small">
        <el-table-column prop="original_name" label="文件名" min-width="180" show-overflow-tooltip/>
        <el-table-column label="学生" width="110"><template #default="s">{{ s.row.student_name || '未绑定' }}</template></el-table-column>
        <el-table-column label="大小 / 页数" width="110"><template #default="s"><span class="cell-sub">{{ fmtSize(s.row.size) }} · {{ s.row.page_count }} 页</span></template></el-table-column>
        <el-table-column label="批阅状态" width="100"><template #default="s"><span class="chip" :class="fileStatus(s.row)[1]">{{ fileStatus(s.row)[0] }}</span></template></el-table-column>
        <el-table-column label="得分 / 正确率" width="110">
          <template #default="s">
            <span v-if="s.row.task_id" class="num cell-sub">{{ fmtScore(tasks.find(t => t.id === s.row.task_id)?.score, tasks.find(t => t.id === s.row.task_id)?.max_score) }}</span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="上传时间" width="126"><template #default="s"><span class="cell-sub">{{ fmtTime(s.row.created_at) }}</span></template></el-table-column>
        <el-table-column label="操作" width="150">
          <template #default="s">
            <el-button v-if="s.row.task_id" link type="primary" @click="router.push(`/tasks/${s.row.task_id}`)">批阅详情 <ArrowRight :size="13"/></el-button>
            <el-button link type="danger" :loading="busyId === 'file-' + s.row.id" :disabled="s.row.task_status === 'processing'" @click="removeFile(s.row)"><Trash2 :size="13"/></el-button>
          </template>
        </el-table-column>
      </el-table>
      <EmptyState v-if="!files.length" :icon="Inbox" title="还没有答卷" text="在上方拖拽或选择文件上传。"/>
    </section>
  </div>
</template>