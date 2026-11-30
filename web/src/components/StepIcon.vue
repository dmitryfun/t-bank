<script setup lang="ts">
import { computed } from 'vue'
import { Plane, Hotel, Car, ShieldCheck, Landmark, Ticket, Wallet, Package } from 'lucide-vue-next'

const props = defineProps<{ type: string; size?: number }>()
const map: Record<string, unknown> = {
  PAYMENT: Landmark, FLIGHT: Plane, HOTEL: Hotel, TRANSFER: Car, INSURANCE: ShieldCheck, TICKET_ISSUE: Ticket, CAPTURE: Wallet,
}
const icon = computed(() => map[props.type] ?? Package)
</script>
<template>
  <component :is="icon" :size="size ?? 18" :stroke-width="2" />
</template>
