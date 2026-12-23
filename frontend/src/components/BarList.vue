<script setup>
import { levelType } from '../stores/app'

const props = defineProps({
  rows: { type: Array, default: () => [] },   // [{label, value, display, tone}]
  max: { type: Number, default: 0 },
  wide: { type: Boolean, default: false },
})
const peak = () => props.max || Math.max(1, ...props.rows.map(r => Number(r.value) || 0))
</script>

<template>
  <div class="bars">
    <div v-for="(row, i) in rows" :key="i" class="bar-row" :class="{ wide }">
      <span class="bar-label" :title="row.label">{{ row.label }}</span>
      <div class="bar-track">
        <div class="bar-fill" :class="row.tone || levelType(row.rate)"
             :style="{ width: (Number(row.value) || 0) > 0 ? Math.max(2, Math.min(100, (Number(row.value) || 0) / peak() * 100)) + '%' : '0%' }"></div>
      </div>
      <span class="bar-value">{{ row.display ?? row.value }}</span>
    </div>
  </div>
</template>