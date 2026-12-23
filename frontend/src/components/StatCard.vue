<script setup>
defineProps({
  label: { type: String, required: true },
  value: { type: [String, Number], default: '—' },
  foot: { type: String, default: '' },
  icon: { type: [Object, Function], default: null },
  tone: { type: String, default: 'indigo' },
  to: { type: String, default: '' },
})
</script>

<template>
  <div class="stat-card" :class="{ clickable: !!to }" :role="to ? 'button' : undefined" :tabindex="to ? 0 : undefined"
       @click="to && $router.push(to)" @keyup.enter="to && $router.push(to)">
    <div v-if="icon" class="stat-icon" :class="tone"><component :is="icon"/></div>
    <span class="stat-label">{{ label }}</span>
    <strong class="stat-value">{{ value }}</strong>
    <small v-if="foot" class="stat-foot">{{ foot }}</small>
  </div>
</template>