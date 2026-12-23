<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Users, Plus, Trash2, Pencil, CircleCheck } from 'lucide-vue-next'
import api from '../api'
import EntityCard from '../components/EntityCard.vue'
import EmptyState from '../components/EmptyState.vue'
import FormCardModal from '../components/FormCardModal.vue'
import { classes, busy, reloadClasses } from '../stores/app'

const router = useRouter()
const createOpen = ref(false)
const form = ref({ name: '', grade: '', subject: '' })
const editVisible = ref(false)
const editForm = ref({})
const editLoading = ref(false)

async function create() {
  if (!form.value.name.trim()) { ElMessage.warning('请先填写班级名称'); return }
  busy.value = 'create'
  try {
    const { data } = await api.post('/classes', { ...form.value, name: form.value.name.trim() })
    form.value = { name: '', grade: '', subject: '' }
    createOpen.value = false
    await reloadClasses()
    ElMessage.success('班级已创建')
    router.push(`/classes/${data.id}`)
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}
function startEdit(row) {
  editForm.value = { id: row.id, name: row.name, grade: row.grade, subject: row.subject }
  editVisible.value = true
}
async function saveEdit() {
  editLoading.value = true
  try {
    const { id, ...payload } = editForm.value
    await api.put(`/classes/${id}`, payload)
    editVisible.value = false
    await reloadClasses()
    ElMessage.success('班级已更新')
  } catch { /* 拦截器已提示 */ } finally { editLoading.value = false }
}
async function remove(row) {
  try { await ElMessageBox.confirm(`删除班级「${row.name}」？该班级的学生档案、作业、答卷与批阅成绩将一并删除，不可恢复。`, '删除班级', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  busy.value = 'del-' + row.id
  try {
    await api.delete(`/classes/${row.id}`)
    await reloadClasses()
    ElMessage.success('班级已删除')
  } catch { /* 拦截器已提示 */ } finally { busy.value = '' }
}

const cards = computed(() => classes.value.map(c => ({
  ...c,
  chips: [
    ...(c.grade ? [{ text: c.grade, tone: 'info' }] : []),
    ...(c.subject ? [{ text: c.subject, tone: 'teal' }] : []),
  ],
  stats: [
    { label: '学生', value: c.student_count },
    { label: '年级', value: c.grade || '—' },
    { label: '学科', value: c.subject || '—' },
  ],
})))
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">班级管理</h1>
      <p class="page-desc">维护班级与学生档案。点击班级卡片查看每个学生的得分情况、成绩趋势与知识点掌握。</p>
    </div>
    <div class="page-head-actions">
      <el-button type="primary" @click="createOpen = true">
        <Plus :size="15"/> 新增班级
      </el-button>
    </div>
  </div>

  <FormCardModal v-model="createOpen" title="新增班级" subtitle="创建后进入详情页添加或批量导入学生" width="620px">
    <div class="form-grid cols-3">
      <label class="field">班级名称<el-input v-model="form.name" placeholder="例如：三年级一班"/></label>
      <label class="field">年级<el-input v-model="form.grade" placeholder="例如：三年级"/></label>
      <label class="field">学科（可选）<el-input v-model="form.subject" placeholder="例如：数学"/></label>
    </div>
    <template #footer>
      <el-button @click="createOpen = false">取消</el-button>
      <el-button type="primary" :loading="busy === 'create'" @click="create"><Plus :size="16"/> 创建并进入详情</el-button>
    </template>
  </FormCardModal>

  <div class="card-grid">
    <EntityCard v-for="c in cards" :key="c.id" :title="c.name" :subtitle="`${c.student_count} 名学生`"
                :chips="c.chips" :stats="c.stats" :to="`/classes/${c.id}`">
      <template #actions>
        <el-button link type="primary" @click="startEdit(c)"><Pencil :size="13"/> 编辑</el-button>
        <el-button link type="danger" :loading="busy === 'del-' + c.id" @click="remove(c)"><Trash2 :size="13"/> 删除</el-button>
      </template>
    </EntityCard>
  </div>
  <EmptyState v-if="!cards.length" :icon="Users" title="还没有班级" text="创建班级后即可添加学生档案，批阅成绩会自动归集到每个学生。">
    <el-button type="primary" plain @click="createOpen = true"><Plus :size="14"/> 新增班级</el-button>
  </EmptyState>

  <FormCardModal v-model="editVisible" title="编辑班级" subtitle="修改后班级列表与详情页同步更新" width="520px">
    <div class="form-grid">
      <label class="field">班级名称<el-input v-model="editForm.name"/></label>
      <label class="field">年级<el-input v-model="editForm.grade"/></label>
      <label class="field">学科<el-input v-model="editForm.subject"/></label>
    </div>
    <template #footer>
      <el-button @click="editVisible = false">取消</el-button>
      <el-button type="primary" :loading="editLoading" @click="saveEdit"><CircleCheck :size="15"/> 保存</el-button>
    </template>
  </FormCardModal>
</template>