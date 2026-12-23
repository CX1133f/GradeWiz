<script setup>
import { ref, watch } from 'vue'
import { Upload, Plus, Trash2, FileCheck } from 'lucide-vue-next'
import { ElMessage } from 'element-plus'
import api from '../api'

const model = defineModel({ type: String, default: '' })
defineProps({ rows: { type: Number, default: 3 }, label: { type: String, default: '参考答案 / 评分细则（比对给分依据）' } })

const MANUAL_HEADER = '【按题参考答案 / 评分细则】'
const LINE_RE = /^第\s*(.+?)\s*题（(客观题|主观题)(?:[，,]\s*(\d+(?:\.\d+)?)\s*分)?）：(.*)$/
const Q_RE = /^\s*第\s*([0-9]+(?:\.[0-9]+)?(?:[（(][^）)]+[）)])?)\s*题\s*[：:、.．]?\s*(.*)$/
const N_RE = /^\s*(\d+(?:\.\d+)?)\s*[.、．:：]\s*(.*)$/

let uid = 0
const mkBlock = (question_no = '', question_type = 'objective', answer = '', score = null) =>
  ({ uid: ++uid, question_no, question_type, answer, score })

const inputRef = ref(null)
const parsing = ref(false)
const dragover = ref(false)
const mode = ref('upload')          // upload=上传自动解析；manual=手动按题录入
const blocks = ref([])

function guessType(text) {
  if (/主观题|解答|证明|简答|作文|按要点给分|评分细则|列式|步骤/.test(text)) return 'subjective'
  return 'objective'
}

function fmtScore(score) {
  const n = Number(score)
  return Number.isFinite(n) && n > 0 ? `${n} 分` : ''
}

function serializeBlocks(list) {
  const valid = list.filter(b => String(b.answer || '').trim())
  if (!valid.length) return ''
  return [
    MANUAL_HEADER,
    ...valid.map(b => {
      const type = b.question_type === 'subjective' ? '主观题' : '客观题'
      const score = fmtScore(b.score)
      const head = `第 ${String(b.question_no).trim() || '?'} 题（${type}${score ? '，' + score : ''}）`
      return `${head}：${String(b.answer || '').trim()}`
    }),
  ].join('\n')
}

function parseBlocks(text) {
  if (!text || !String(text).trim().startsWith(MANUAL_HEADER)) return null
  const result = []
  for (const line of String(text).split('\n').slice(1)) {
    const m = line.match(LINE_RE)
    if (m) result.push(mkBlock(m[1], m[2] === '主观题' ? 'subjective' : 'objective', m[4], m[3] ? Number(m[3]) : null))
    else if (result.length) result[result.length - 1].answer += '\n' + line
  }
  return result
}

/** 将上传解析出的参考文本内容拆成可编辑的题目块 */
function parseTextToBlocks(text) {
  if (!text || !text.trim()) return []
  const own = parseBlocks(text)
  if (own?.length) return own
  const result = []
  for (const line of String(text).replace(/\r\n/g, '\n').split('\n')) {
    if (!line.trim()) continue
    const q = line.match(Q_RE) || line.match(N_RE)
    if (q) {
      const body = q[2] || ''
      result.push(mkBlock(q[1].trim(), guessType(body), body.trim()))
    } else if (result.length) {
      const last = result[result.length - 1]
      last.answer = (last.answer ? last.answer + '\n' : '') + line.trim()
      if (last.question_type === 'objective' && guessType(line) === 'subjective') last.question_type = 'subjective'
    } else {
      result.push(mkBlock('1', guessType(line), line.trim()))
    }
  }
  return result.length ? result : [mkBlock('1', 'objective', String(text).trim())]
}

function currentSerialized() {
  return serializeBlocks(blocks.value)
}

function initFromModel(val) {
  const parsed = parseBlocks(val)
  if (parsed) {
    mode.value = 'manual'
    blocks.value = parsed.length ? parsed : [mkBlock()]
  } else {
    mode.value = 'upload'
    blocks.value = val ? parseTextToBlocks(val) : []
  }
}

let suppressSync = false
watch(model, val => {
  if (val === currentSerialized()) return
  suppressSync = true
  initFromModel(val)
  suppressSync = false
}, { immediate: true })

watch(blocks, () => {
  if (!suppressSync) model.value = currentSerialized()
}, { deep: true, flush: 'sync' })

function setMode(next) {
  mode.value = next
  if (!blocks.value.length) blocks.value = [mkBlock('1')]
}
function nextNo() {
  const numbers = blocks.value.map(b => parseInt(b.question_no, 10)).filter(n => Number.isFinite(n))
  return String(numbers.length ? Math.max(...numbers) + 1 : blocks.value.length + 1)
}
function addBlock() {
  blocks.value.push(mkBlock(nextNo()))
}
function removeBlock(i) {
  blocks.value.splice(i, 1)
}

async function parseFile(file) {
  if (!file) return
  parsing.value = true
  try {
    const form = new FormData()
    form.append('file', file)
    const { data } = await api.post('/parse/answer-file', form, { timeout: 600000 })
    blocks.value = parseTextToBlocks(data.text)
    if (data.notice) ElMessage.warning(data.notice + '；已按文本拆分为题目块，可直接修改')
    else ElMessage.success(`已解析出 ${blocks.value.length} 个题目块，可直接修改`)
  } catch { /* 拦截器已提示 */ } finally { parsing.value = false }
}
function onFileChange(e) {
  parseFile(e.target.files?.[0])
  e.target.value = ''
}
function onDrop(e) {
  dragover.value = false
  parseFile(e.dataTransfer?.files?.[0])
}
</script>

<template>
  <div class="criteria-field">
    <input ref="inputRef" type="file" accept=".jpg,.jpeg,.png,.webp,.pdf,.docx,.txt,.md" class="file-input-hidden"
           tabindex="-1" aria-hidden="true" @change="onFileChange"/>
    <div class="row mb-3">
      <span class="section-label" style="margin:0">{{ label }}</span>
      <span class="spacer"></span>
      <div class="segmented">
        <button type="button" :class="{ active: mode === 'upload' }" @click="setMode('upload')">上传自动解析</button>
        <button type="button" :class="{ active: mode === 'manual' }" @click="setMode('manual')">手动按题录入</button>
      </div>
    </div>

    <div v-if="mode === 'upload'" class="criteria-upload" :class="{ dragover }"
         @dragover.prevent="dragover = true" @dragleave.prevent="dragover = false" @drop.prevent="onDrop">
      <div class="criteria-upload-icon"><FileCheck :size="20"/></div>
      <div class="criteria-upload-text">
        <b>上传参考答案文件，自动解析为题目块</b>
        <p>支持图片 / PDF / DOCX / TXT；解析后可逐题修改题号、题型与评分细则</p>
      </div>
      <el-button size="small" type="primary" plain :loading="parsing" @click="inputRef?.click()"><Upload :size="14"/> 选择文件</el-button>
    </div>

    <div v-if="blocks.length" class="criteria-blocks mt-3">
      <div v-if="mode === 'upload'" class="row mb-1">
        <span class="muted">解析结果（可直接修改）</span>
        <span class="spacer"></span>
        <el-button link type="danger" size="small" @click="blocks = []"><Trash2 :size="13"/> 清空</el-button>
      </div>
      <div v-for="(b, i) in blocks" :key="b.uid" class="criteria-block">
        <div class="criteria-block-head">
          <span class="criteria-index">题目块 {{ i + 1 }}</span>
          <el-input v-model="b.question_no" size="small" style="width:96px" placeholder="题号，如 1" aria-label="题号"/>
          <el-select v-model="b.question_type" size="small" style="width:110px" aria-label="题目类型">
            <el-option label="客观题" value="objective"/>
            <el-option label="主观题" value="subjective"/>
          </el-select>
          <span class="q-score-label">分值</span>
          <el-input-number v-model="b.score" size="small" style="width:96px" :min="0" :max="1000" :precision="1"
                           :controls="false" placeholder="如 10" aria-label="分值"/>
          <span class="muted">分</span>
          <span class="spacer"></span>
          <el-button link type="danger" size="small" aria-label="删除该题目块" @click="removeBlock(i)"><Trash2 :size="14"/></el-button>
        </div>
        <el-input v-model="b.answer" type="textarea" autosize maxlength="6000"
                  :placeholder="b.question_type === 'objective' ? '填写参考答案，如：A / x=3；可附给分说明' : '填写评分细则，如：列式 4 分、计算 4 分、作答完整 2 分；按要点给分'"
                  :aria-label="`题目块 ${i + 1} 参考答案与评分细则`"/>
      </div>
      <button type="button" class="criteria-add" @click="addBlock"><Plus :size="15"/> 添加题目块</button>
    </div>
    <p class="muted mt-2">作业 / 试卷批改只将学生答案与参考答案比较给分，请尽量提供；题目类型仅分「客观题 / 主观题」。也可在「题目与切块」为每道题单独填写参考答案。</p>
  </div>
</template>
