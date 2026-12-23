<script setup>
import { ArrowLeft } from 'lucide-vue-next'
import { useSmartBack } from '../smartBack'

const props = defineProps({
  back: { type: String, default: '' },
  backText: { type: String, default: '返回' },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  chips: { type: Array, default: () => [] },
})
const goBack = useSmartBack(() => props.back)
</script>

<template>
  <div class="detail-head">
    <div class="detail-head-main">
      <button v-if="back" type="button" class="link-btn mb-3" @click="goBack"><ArrowLeft :size="13"/> {{ backText }}</button>
      <div class="row wrap" style="gap:10px">
        <h1 class="page-title">{{ title }}</h1>
        <span v-for="(c, i) in chips" :key="i" class="chip" :class="c.tone || 'info'">{{ c.text }}</span>
      </div>
      <p v-if="subtitle" class="page-desc mt-2">{{ subtitle }}</p>
    </div>
    <div class="page-head-actions"><slot name="actions"/></div>
  </div>
</template>