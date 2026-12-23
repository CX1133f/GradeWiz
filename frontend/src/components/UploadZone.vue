<script setup>
import { ref } from 'vue'
import { Upload, FileText, X } from 'lucide-vue-next'
import { ElMessage } from 'element-plus'
import api from '../api'
import { fmtSize } from '../stores/app'

const props = defineProps({
  assignmentId: { type: Number, default: null },
  buttonText: { type: String, default: '上传并创建批阅任务' },
  hint: { type: String, default: 'JPG / PNG / WEBP / PDF · 单文件 ≤ 20MB · 支持一次选择多份' },
})
const emit = defineEmits(['uploaded'])

const picked = ref([])
const dragover = ref(false)
const uploading = ref(false)
const inputRef = ref(null)
const inputKey = ref(0)

function addFiles(list) {
  const incoming = Array.from(list || [])
  const known = new Set(picked.value.map(f => f.name + f.size))
  for (const file of incoming) if (!known.has(file.name + file.size)) picked.value.push(file)
}
function onPick(e) { addFiles(e.target.files); e.target.value = '' }
function onDrop(e) { dragover.value = false; addFiles(e.dataTransfer?.files) }
function remove(i) { picked.value.splice(i, 1) }

async function upload() {
  if (!props.assignmentId || !picked.value.length) return
  uploading.value = true
  try {
    const form = new FormData()
    picked.value.forEach(f => form.append('files', f))
    const { data } = await api.post(`/assignments/${props.assignmentId}/upload`, form, { timeout: 180000 })
    picked.value = []
    inputKey.value++
    ElMessage.success(`已上传 ${data.uploaded} 份答卷，批阅任务已创建`)
    emit('uploaded', data)
  } catch { /* 拦截器已提示 */ } finally { uploading.value = false }
}
</script>

<template>
  <div class="upload-zone" :class="{ dragover }" @dragover.prevent="dragover = true" @dragleave.prevent="dragover = false" @drop.prevent="onDrop">
    <div class="up-icon"><Upload :size="22"/></div>
    <b>拖拽答卷到此处，或点击选择文件</b>
    <p>{{ hint }}</p>
    <input ref="inputRef" :key="inputKey" type="file" multiple accept=".jpg,.jpeg,.png,.webp,.pdf"
           class="file-input-hidden" tabindex="-1" aria-hidden="true" @change="onPick"/>
    <el-button type="primary" plain :disabled="!assignmentId" @click="inputRef?.click()"><Upload :size="15"/> 选择答卷文件</el-button>
    <div v-if="picked.length" class="file-chips">
      <el-tag v-for="(f, i) in picked" :key="f.name + i" closable type="info" effect="plain" @close="remove(i)">
        <FileText :size="12" style="vertical-align:-2px"/> {{ f.name }} · {{ fmtSize(f.size) }}
      </el-tag>
    </div>
    <p v-else class="muted">尚未选择文件</p>
    <el-button type="primary" :loading="uploading" :disabled="!picked.length || !assignmentId" @click="upload">
      <Upload :size="15"/> {{ buttonText }}<template v-if="picked.length">（{{ picked.length }} 份）</template>
    </el-button>
  </div>
</template>