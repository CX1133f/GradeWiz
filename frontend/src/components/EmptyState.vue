<script setup>
defineProps({
  icon: { type: [Object, Function], default: null },
  title: { type: String, default: '暂无数据' },
  text: { type: String, default: '' },
})
</script>

<template>
  <div class="empty">
    <div v-if="icon" class="empty-icon"><component :is="icon" :size="22"/></div>
    <b>{{ title }}</b>
    <p v-if="text">{{ text }}</p>
    <slot/>
  </div>
</template>