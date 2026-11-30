<script setup lang="ts">
import { computed } from 'vue'
import { Plane, Hotel, Car, ShieldCheck, Landmark, Package } from 'lucide-vue-next'

const props = defineProps<{ code: string; size?: number }>()
const icon = computed(() => {
  const c = props.code.toLowerCase()
  if (/air|avia|flight|fly|plane/.test(c)) return Plane
  if (/hotel|stay|room/.test(c)) return Hotel
  if (/transf|taxi|car|bus/.test(c)) return Car
  if (/insur|strah|shield|polis/.test(c)) return ShieldCheck
  if (/bank|pay|card|acq/.test(c)) return Landmark
  return Package
})
</script>
<template>
  <component :is="icon" :size="size ?? 18" :stroke-width="2" />
</template>
