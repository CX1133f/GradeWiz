<script setup>
import { ArrowRight } from 'lucide-vue-next'

defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  chips: { type: Array, default: () => [] },      // [{text, tone}]
  stats: { type: Array, default: () => [] },      // [{label, value}]
  progress: { type: Object, default: null },      // {done, total}
  to: { type: String, default: '' },
  tone: { type: String, default: 'indigo' },
})
const emit = defineEmits(['open'])
</script>

<template>
  <article class="entity-card" :class="tone" :role="to ? 'button' : undefined" :tabindex="to ? 0 : undefined"
           @click="to ? $router.push(to) : emit('open')" @keyup.enter="to ? $router.push(to) : emit('open')">
    <div class="entity-head">
      <div class="entity-title">
        <b>{{ title }}</b>
        <small v-if="subtitle">{{ subtitle }}</small>
      </div>
      <ArrowRight :size="16" class="entity-arrow"/>
    </div>
    <div v-if="chips.length" class="entity-chips">
      <span v-for="(c, i) in chips" :key="i" class="chip" :class="c.tone || 'info'">{{ c.text }}</span>
    </div>
    <div v-if="stats.length" class="entity-stats">
      <div v-for="(s, i) in stats" :key="i"><span>{{ s.label }}</span><b class="num">{{ s.value }}</b></div>
    </div>
    <div v-if="progress && progress.total" class="entity-progress">
      <div class="progress-track"><div class="progress-fill" :style="{ width: Math.min(100, progress.done / progress.total * 100) + '%' }"></div></div>
      <small class="muted">{{ progress.done }} / {{ progress.total }} 已确认</small>
    </div>
    <div v-if="$slots.actions" class="entity-actions" @click.stop>
      <slot name="actions"/>
    </div>
  </article>
</template>