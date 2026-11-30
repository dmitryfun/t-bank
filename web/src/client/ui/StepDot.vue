<script setup lang="ts">
// Значок статуса шага: жёлтая галочка рисуется штрихом, в работе — фирменная дуга, ошибки и откаты — свои цвета.
import { X, Undo2, Minus, Clock } from 'lucide-vue-next'
import TbSpinner from './TbSpinner.vue'

defineProps<{ status: string }>()
</script>

<template>
  <div class="size-6 shrink-0 grid place-items-center">
    <Transition name="dot" mode="out-in">
      <span v-if="status === 'CONFIRMED'" key="ok" class="size-6 rounded-full bg-[#FFDD2D] grid place-items-center pop">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path class="draw" d="M3 7.4 5.8 10 11 4.2" stroke="#333" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" /></svg>
      </span>
      <span v-else-if="status === 'FAILED'" key="bad" class="size-6 rounded-full bg-[#F52222] text-white grid place-items-center pop"><X :size="14" :stroke-width="3" /></span>
      <span v-else-if="status === 'COMPENSATED'" key="undo" class="size-6 rounded-full bg-[#E1E3E4] text-[#333] grid place-items-center pop"><Undo2 :size="13" :stroke-width="2.6" /></span>
      <span v-else-if="status === 'SKIPPED'" key="skip" class="size-6 rounded-full border-2 border-[#C6CAD0] text-[#9299A2] grid place-items-center"><Minus :size="12" :stroke-width="3" /></span>
      <span v-else-if="status === 'UNKNOWN' || status === 'COMPENSATION_FAILED'" key="warn" class="size-6 rounded-full border-2 border-[#FAA805] text-[#FAA805] grid place-items-center pop"><Clock :size="13" :stroke-width="2.6" /></span>
      <span v-else-if="status === 'WAITING'" key="wait" class="size-6 rounded-full bg-[#E1E3E4]" />
      <TbSpinner v-else key="spin" :size="24" />
    </Transition>
  </div>
</template>

<style scoped>
.dot-enter-active, .dot-leave-active { transition: opacity .15s, transform .15s; }
.dot-enter-from, .dot-leave-to { opacity: 0; transform: scale(.6); }
</style>
