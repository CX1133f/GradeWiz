<script setup>
import { onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  width: { type: String, default: '720px' },
})
const emit = defineEmits(['update:modelValue'])

function close() {
  emit('update:modelValue', false)
}
function onKeydown(e) {
  if (e.key === 'Escape' && props.modelValue) close()
}
watch(() => props.modelValue, open => {
  if (open) document.addEventListener('keydown', onKeydown)
  else document.removeEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <Transition name="card-modal">
      <div v-if="modelValue" class="card-modal-mask" @mousedown.self="close">
        <div class="card-modal" :style="{ maxWidth: width }" role="dialog" aria-modal="true" :aria-label="title">
          <div class="card-modal-head">
            <div>
              <h3>{{ title }}</h3>
              <p v-if="subtitle">{{ subtitle }}</p>
            </div>
            <button type="button" class="icon-btn" aria-label="关闭" @click="close"><X :size="17"/></button>
          </div>
          <div class="card-modal-body"><slot/></div>
          <div v-if="$slots.footer" class="card-modal-foot"><slot name="footer"/></div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
