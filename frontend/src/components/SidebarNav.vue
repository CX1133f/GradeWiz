<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { navGroups } from '../router'
import { dashboard } from '../stores/app'

const route = useRoute()
const taskBadge = computed(() => (dashboard.value.awaiting_review || 0) + (dashboard.value.pending_tasks || 0))
const isActive = path => route.path === path || route.path.startsWith(path + '/')
</script>

<template>
  <nav class="nav" aria-label="主导航">
    <div v-for="g in navGroups" :key="g.label" class="nav-group">
      <div class="nav-label">{{ g.label }}</div>
      <RouterLink
        v-for="item in g.items" :key="item.path" :to="item.path"
        class="nav-item" :class="{ active: isActive(item.path) }"
        :aria-current="isActive(item.path) ? 'page' : undefined"
      >
        <component :is="item.icon" :size="18"/>
        <span>{{ item.name }}</span>
        <span v-if="item.badge === 'tasks' && taskBadge" class="nav-badge">{{ taskBadge > 99 ? '99+' : taskBadge }}</span>
      </RouterLink>
    </div>
  </nav>
</template>