<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { parseDate } from '../utils/format'
const props = defineProps<{ to: string | null }>()
const now = ref(Date.now())
const t = window.setInterval(() => (now.value = Date.now()), 250)
onBeforeUnmount(() => clearInterval(t))
const left = computed(() => {
  const d = parseDate(props.to)
  return d ? Math.max(0, Math.floor((d.getTime() - now.value) / 1000)) : null
})
const text = computed(() => {
  if (left.value === null) return ''
  const m = Math.floor(left.value / 60), s = left.value % 60
  return `${m}:${String(s).padStart(2, '0')}`
})
</script>
<template>
  <span v-if="left !== null" class="tnum font-mono font-semibold" :class="left < 30 ? 'text-red-500' : ''">{{ text }}</span>
</template>
