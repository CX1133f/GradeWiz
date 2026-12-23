<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Settings, CircleCheck, Plug, TriangleAlert } from 'lucide-vue-next'
import api from '../api'
import EmptyState from '../components/EmptyState.vue'
import { aiSettings, loadAll, pageLoading } from '../stores/app'

const UNSAVED_KEY = 'zy_settings_unsaved'
const EDITABLE_KEYS = [
  'ai_model_1', 'ai_model_2', 'ai_model_3',
  'model1_provider', 'model2_provider', 'model3_provider',
  'model1_base_url', 'model2_base_url', 'model3_base_url',
  'model1_api_key', 'model2_api_key', 'model3_api_key',
  'model1_vision', 'model2_vision', 'model3_vision',
  'ai_timeout_seconds', 'dispute_percent', 'max_diff',
  'ocr_provider', 'ocr_base_url', 'ocr_api_key', 'ocr_model',
]
function snapshot() {
  const s = aiSettings.value
  if (!s) return ''
  return JSON.stringify(EDITABLE_KEYS.map(k => [k, s[k] ?? '']))
}
const initialSnapshot = ref('')
const dirty = computed(() => !!aiSettings.value && !!initialSnapshot.value && snapshot() !== initialSnapshot.value)
const flagChecked = ref(false)
function checkUnsavedNotice() {
  if (flagChecked.value || !aiSettings.value) return
  flagChecked.value = true
  if (sessionStorage.getItem(UNSAVED_KEY) === '1') {
    sessionStorage.removeItem(UNSAVED_KEY)
    ElMessage.warning('上次刷新前 API 设置尚未保存，请确认当前配置并点击「保存配置」')
  }
}
watch(aiSettings, () => {
  if (aiSettings.value && !initialSnapshot.value) {
    initialSnapshot.value = snapshot()
    checkUnsavedNotice()
  }
}, { immediate: true })
function onBeforeUnload() {
  if (!dirty.value) return
  sessionStorage.setItem(UNSAVED_KEY, '1')
  ElMessage.warning('API 设置尚未保存，刷新后改动将丢失')
}
onMounted(() => {
  window.addEventListener('beforeunload', onBeforeUnload)
  checkUnsavedNotice()
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', onBeforeUnload))
onBeforeRouteLeave(() => {
  if (!dirty.value) return true
  ElMessage.warning('API 设置尚未保存，请先点击「保存配置」或撤销修改')
  return false
})

const saving = ref(false)
const testing = ref('')
const slots = [{ n: 1, role: '初评' }, { n: 2, role: '初评' }, { n: 3, role: '仲裁' }]

const providerOptions = computed(() => aiSettings.value?.llm_provider_options || [])
const providerMeta = v => providerOptions.value.find(o => o.value === v)
const slotProvider = n => aiSettings.value?.[`model${n}_provider`] || 'openai'
const slotMeta = n => providerMeta(slotProvider(n))
const ocrMeta = computed(() => providerMeta(aiSettings.value?.ocr_provider))
const ocrIsApi = computed(() => !!aiSettings.value && !['none', 'paddle'].includes(aiSettings.value.ocr_provider))
const arbiterSame = computed(() => {
  const s = aiSettings.value
  if (!s) return false
  return s.ai_model_1 === s.ai_model_3 && s.model1_provider === s.model3_provider && s.model1_base_url === s.model3_base_url
})
const textOnlyModels = computed(() => [1, 2, 3].filter(n => aiSettings.value?.[`model${n}_vision`] === false))

function applyProvider(scopeKey) {
  const s = aiSettings.value
  if (!s) return
  const provider = scopeKey === 'ocr' ? s.ocr_provider : s[`model${scopeKey}_provider`]
  const meta = providerMeta(provider)
  if (!meta) return
  const key = scopeKey === 'ocr' ? 'ocr_base_url' : `model${scopeKey}_base_url`
  const known = providerOptions.value.map(o => o.base_url).filter(Boolean)
  const current = (s[key] || '').trim()
  // 切换厂商时，若当前是旧厂商的官方默认地址（含「自定义」清空场景），同步跟随新厂商，避免请求仍打到旧厂商
  if (!current || known.includes(current)) s[key] = meta.base_url || ''
}

function payload() {
  const data = { ...aiSettings.value }
  for (const k of ['ocr_api_key', 'model1_api_key', 'model2_api_key', 'model3_api_key']) {
    if (!data[k]) delete data[k]
    delete data[k + '_masked']
    delete data[k + '_set']
  }
  delete data.ocr_provider_options
  delete data.llm_provider_options
  delete data.ocr_effective
  delete data.ai_max_pages
  for (const n of [1, 2, 3]) delete data['model' + n + '_effective']
  return data
}

async function save() {
  const s = aiSettings.value
  for (const n of [1, 2, 3]) {
    if (!s['model' + n + '_api_key'] && !s['model' + n + '_api_key_set']) { ElMessage.warning(`模型 ${n} 尚未配置 API Key`); return }
  }
  if (ocrIsApi.value && !s.ocr_api_key && !s.ocr_api_key_set) { ElMessage.warning('OCR 尚未配置 API Key'); return }
  saving.value = true
  try {
    await api.put('/settings/ai', payload())
    await loadAll()
    initialSnapshot.value = snapshot()
    sessionStorage.removeItem(UNSAVED_KEY)
    ElMessage.success('API 配置已保存，立即生效')
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

async function test(target) {
  testing.value = target
  try {
    const { data } = await api.post('/settings/ai/test', { ...payload(), target }, { timeout: 60000 })
    ElMessage[data.ok ? 'success' : 'error'](data.message)
  } catch { /* 拦截器已提示 */ } finally { testing.value = '' }
}
</script>

<template>
  <div class="page-head">
    <div class="page-head-main">
      <h1 class="page-title">API 设置</h1>
      <p class="page-desc">三个评分模型可分别来自不同厂商；保存后立即生效，密钥脱敏存储。</p>
    </div>
    <div class="page-head-actions">
      <el-button type="primary" :loading="saving" @click="save"><CircleCheck :size="15"/> 保存配置</el-button>
    </div>
  </div>

  <template v-if="aiSettings">
    <div v-if="arbiterSame" class="hint-box warn mb-4">
      <TriangleAlert :size="14" style="vertical-align:-2px"/>
      模型 1 与模型 3 当前是同一个模型，仲裁独立性不足。建议把模型 3 换成另一厂商或另一型号的视觉模型。
    </div>
    <div v-if="textOnlyModels.length" class="hint-box warn mb-4">
      <TriangleAlert :size="14" style="vertical-align:-2px"/>
      模型 {{ textOnlyModels.join('、') }} 已关闭「支持图片输入」，批阅时只传入 OCR 识别文本；请确保已配置可用的 OCR 方案（未配置时将自动选用支持视觉的模型做文字识别）。
    </div>

    <section class="panel">
      <div class="panel-head"><div><h3>三模型评分 API</h3><p>模型 1、2、3 同时批阅；模型 1、2 形成初评共识，模型 3 的分数仅在分歧题上参与仲裁</p></div></div>
      <div class="hint-box mb-4">
        模型 1 同时是主模型：还用于 AI 提取题目、考生信息识别、答案整理与教学建议。
      </div>
      <div class="model-grid">
        <div v-for="m in slots" :key="m.n" class="model-card" :class="{ arbiter: m.n === 3 }">
          <div class="model-head"><b>模型 {{ m.n }}</b><span class="chip" :class="m.n === 3 ? 'warn' : 'primary'">{{ m.role }}</span></div>
          <label class="field">厂商
            <el-select v-model="aiSettings['model' + m.n + '_provider']" @change="applyProvider(m.n)">
              <el-option v-for="o in providerOptions" :key="o.value" :label="o.label" :value="o.value"/>
            </el-select>
          </label>
          <label class="field">模型名称<el-input v-model="aiSettings['ai_model_' + m.n]" :placeholder="slotMeta(m.n)?.model_hint || 'qwen-vl-max'"/></label>
          <label class="field">Base URL<el-input v-model="aiSettings['model' + m.n + '_base_url']" :placeholder="slotMeta(m.n)?.base_url || 'https://api.openai.com/v1'"/></label>
          <label class="field">API Key
            <el-input v-model="aiSettings['model' + m.n + '_api_key']" type="password" show-password
                      :placeholder="aiSettings['model' + m.n + '_api_key_set'] ? `已保存 ${aiSettings['model' + m.n + '_api_key_masked']}，留空则不修改` : '请填写该模型的 API Key'"/>
          </label>
          <div class="model-vision">
            <span class="switch-item">支持图片输入<el-switch v-model="aiSettings['model' + m.n + '_vision']"/></span>
            <small v-if="aiSettings['model' + m.n + '_vision'] === false">关闭后该模型不接收图片，改走 OCR 识别文本</small>
          </div>
          <div class="model-foot">
            <span>{{ slotMeta(m.n)?.label || '自定义 OpenAI 兼容' }}</span>
            <el-button link type="primary" size="small" :loading="testing === 'model' + m.n" @click="test('model' + m.n)"><Plug :size="13"/> 测试连接</el-button>
          </div>
        </div>
      </div>
    </section>

    <section class="panel mt-5">
      <div class="panel-head"><div><h3>评分参数</h3><p>分差阈值 = min(最大分差, 该题满分 × 百分比)</p></div></div>
      <div class="form-grid cols-3">
        <label class="field">请求超时（秒）<el-input-number v-model="aiSettings.ai_timeout_seconds" :min="10" :max="600"/></label>
        <label class="field">分差阈值百分比 %<el-input-number v-model="aiSettings.dispute_percent" :min="0" :max="100"/></label>
        <label class="field">最大分差（分）<el-input-number v-model="aiSettings.max_diff" :min="0" :max="50"/></label>
      </div>
    </section>

    <section class="panel mt-5">
      <div class="panel-head"><div><h3>OCR 方案</h3><p>关闭「支持图片输入」的模型将只使用 OCR 识别文本评分；对视觉模型则作为辅助</p></div>
        <el-button v-if="ocrIsApi" :loading="testing === 'ocr'" @click="test('ocr')"><Plug :size="14"/> 测试 OCR 连接</el-button>
      </div>
      <div class="form-grid cols-3">
        <label class="field">OCR 提供方
          <el-select v-model="aiSettings.ocr_provider" @change="applyProvider('ocr')">
            <el-option v-for="o in aiSettings.ocr_provider_options" :key="o.value" :label="o.label" :value="o.value"/>
          </el-select>
        </label>
        <template v-if="ocrIsApi">
          <label class="field">OCR Base URL<el-input v-model="aiSettings.ocr_base_url" :placeholder="ocrMeta?.base_url || 'https://api.openai.com/v1'"/></label>
          <label class="field">OCR API Key
            <el-input v-model="aiSettings.ocr_api_key" type="password" show-password
                      :placeholder="aiSettings.ocr_api_key_set ? `已保存 ${aiSettings.ocr_api_key_masked}，留空则不修改` : '请填写 OCR API Key'"/>
          </label>
          <label v-if="ocrMeta?.ocr_mode !== 'tool'" class="field">OCR 模型<el-input v-model="aiSettings.ocr_model" :placeholder="ocrMeta?.ocr_hint || 'glm-ocr'"/></label>
          <div v-else class="hint-box">官方 OCR 工具接口，无需模型名</div>
        </template>
        <div v-else-if="aiSettings.ocr_provider === 'paddle'" class="hint-box">本地 PaddleOCR：需先安装 backend/requirements-ocr.txt</div>
        <div v-else class="hint-box">不使用 OCR：文字识别由开启图片输入的评分模型直接完成；若存在关闭图片输入的模型，将自动选用支持视觉的模型做 OCR</div>
      </div>
    </section>
  </template>
  <div v-else-if="pageLoading" class="panel">
    <div class="skeleton line"></div>
    <div class="skeleton line short"></div>
    <div class="model-grid mt-4">
      <div v-for="i in 3" :key="i" class="skeleton card"></div>
    </div>
  </div>
  <EmptyState v-else :icon="Settings" title="配置读取失败" text="未能读取当前 API 设置，请检查后端服务是否正常后刷新页面。">
    <el-button type="primary" plain @click="loadAll">重新读取</el-button>
  </EmptyState>
</template>