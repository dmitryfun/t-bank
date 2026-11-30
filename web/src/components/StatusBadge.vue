<script setup lang="ts">
import { computed } from 'vue'
import { ORDER_STATUS } from '../utils/format'
import type { OrderStatus } from '../api'
const props = defineProps<{ status: OrderStatus | string }>()
const meta = computed(() => ORDER_STATUS[props.status as OrderStatus] ?? { label: props.status, cls: 'bg-zinc-100 text-zinc-700' })
</script>
<template>
  <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 h-6 text-xs font-semibold whitespace-nowrap" :class="meta.cls">
    <span v-if="status === 'PROCESSING' || status === 'COMPENSATING'" class="size-1.5 rounded-full bg-current animate-pulse" />
    {{ meta.label }}
  </span>
</template>
