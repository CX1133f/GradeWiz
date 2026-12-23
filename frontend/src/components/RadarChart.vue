<script setup>
import { computed } from 'vue'

const props = defineProps({
  points: { type: Array, default: () => [] },      // [{name, rate}]
  compare: { type: Array, default: () => [] },     // 同知识点的班级平均，用于对照
  size: { type: Number, default: 260 },
  label: { type: String, default: '学生' },
  compareLabel: { type: String, default: '班级' },
})

const MAX = 8
const PAD = 66                      // 给轴标签预留的画布边距，避免文字压到多边形
const shown = computed(() => props.points.slice(0, MAX))
const compareMap = computed(() => Object.fromEntries(props.compare.map(p => [p.name, p.rate])))
const hasCompare = computed(() => shown.value.some(p => compareMap.value[p.name] != null))

const total = computed(() => props.size + PAD * 2)
const center = computed(() => total.value / 2)
const radius = computed(() => props.size / 2 - 6)

function coord(index, value) {
  const angle = (Math.PI * 2 * index) / Math.max(1, shown.value.length) - Math.PI / 2
  const r = radius.value * Math.max(0, Math.min(100, value ?? 0)) / 100
  return [center.value + r * Math.cos(angle), center.value + r * Math.sin(angle)]
}
const polygon = values => values.map((v, i) => coord(i, v).map(n => n.toFixed(1)).join(',')).join(' ')
const primary = computed(() => polygon(shown.value.map(p => p.rate)))
const secondary = computed(() => polygon(shown.value.map(p => compareMap.value[p.name] ?? 0)))
const rings = [25, 50, 75, 100]
const ringPoints = ring => polygon(shown.value.map(() => ring))

// 轴标签：沿角度外推，并按象限决定对齐方式，保证不压住多边形与相邻文字
const axes = computed(() => shown.value.map((p, i) => {
  const angle = (Math.PI * 2 * i) / Math.max(1, shown.value.length) - Math.PI / 2
  const cos = Math.cos(angle)
  const sin = Math.sin(angle)
  const lx = center.value + (radius.value + 30) * cos
  const ly = center.value + (radius.value + 30) * sin
  const anchor = Math.abs(cos) < 0.25 ? 'middle' : cos > 0 ? 'start' : 'end'
  const baseline = sin < -0.35 ? 'auto' : sin > 0.35 ? 'hanging' : 'middle'
  const dy = sin < -0.35 ? -6 : sin > 0.35 ? 8 : 0
  return { name: p.name, x: coord(i, 100)[0], y: coord(i, 100)[1], lx, ly, anchor, baseline, dy, rate: p.rate }
}))
const short = name => name.length > 8 ? name.slice(0, 7) + '…' : name
</script>

<template>
  <div v-if="shown.length >= 3" class="radar-wrap">
    <svg class="radar-svg" :width="total" :height="total" :viewBox="`0 0 ${total} ${total}`" role="img"
         :aria-label="`知识点掌握雷达图：${shown.map(p => p.name + ' ' + (p.rate ?? 0) + '%').join('，')}`">
      <polygon v-for="ring in rings" :key="ring" :points="ringPoints(ring)" fill="none" stroke="#e4e8f2" stroke-width="1"/>
      <line v-for="(a, i) in axes" :key="'ax' + i" :x1="center" :y1="center" :x2="a.x" :y2="a.y" stroke="#e9edf5" stroke-width="1"/>
      <polygon v-if="hasCompare" :points="secondary" fill="rgba(15,118,110,.12)" stroke="#0f766e" stroke-width="1.5" stroke-dasharray="4 3" stroke-linejoin="round"/>
      <polygon :points="primary" fill="rgba(67,56,202,.16)" stroke="#4338ca" stroke-width="2" stroke-linejoin="round"/>
      <circle v-for="(p, i) in shown" :key="'pt' + i" :cx="coord(i, p.rate)[0]" :cy="coord(i, p.rate)[1]" r="3.5"
              fill="#4338ca" stroke="#ffffff" stroke-width="1.5"/>
      <text v-for="(a, i) in axes" :key="'lb' + i" :x="a.lx" :y="a.ly" :dy="a.dy" :text-anchor="a.anchor"
            :dominant-baseline="a.baseline" font-size="11.5" fill="#4e5972">{{ short(a.name) }}</text>
    </svg>
    <div class="radar-legend">
      <div><i style="background:#4338ca"></i><span>{{ label }}</span></div>
      <div v-if="hasCompare"><i style="background:#0f766e"></i><span>{{ compareLabel }}</span></div>
      <div v-for="p in shown" :key="'lg' + p.name" :title="p.name">
        <span class="muted">{{ short(p.name) }}</span><b>{{ p.rate == null ? '—' : p.rate + '%' }}</b>
      </div>
    </div>
  </div>
  <div v-else class="empty-hint">知识点不足 3 个，暂不绘制雷达图；批改更多题目后会自动生成。</div>
</template>
