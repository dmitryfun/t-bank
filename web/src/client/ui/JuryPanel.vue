<script setup lang="ts">
// «Для жюри»: какой сбой вброшен в этот заказ, как должна повести себя система и что она сделала на самом деле
// (журнал оркестратора вживую и вердикт независимого аудитора).
import { computed, ref, watch } from 'vue'
import { ChevronDown, FlaskConical, ShieldCheck, ShieldAlert } from 'lucide-vue-next'
import type { OrderEvent } from '../../api'
import { HIDDEN_EVENTS, JURY } from '../jury'
import { parseDate } from '../../utils/format'

const props = defineProps<{ orderId: string; events: OrderEvent[]; createdAt?: string }>()
const scenario = computed(() => {
  const e = props.events.find((x) => x.type === 'SCENARIO_ATTACHED')
  const code = (e?.payload as { scenario?: string } | null)?.scenario
  return code ? { code, ...JURY[code] } : null
})
const open = ref(false)
watch(scenario, (s) => { if (s) open.value = true }, { immediate: true })

const t0 = computed(() => parseDate(props.createdAt)?.getTime() ?? 0)
const rows = computed(() => props.events.filter((e) => !HIDDEN_EVENTS.has(e.type) && e.type !== 'SCENARIO_ATTACHED').map((e) => ({
  id: e.id,
  t: t0.value ? Math.max(0, ((parseDate(e.created_at)?.getTime() ?? 0) - t0.value) / 1000) : 0,
  msg: e.message,
  level: e.level,
  key: ['WORKER_CRASHED', 'WORKER_TAKEOVER', 'RECOVERY', 'STATUS_RESOLVED', 'STATUS_NOT_FOUND', 'STEP_UNKNOWN', 'STEP_FAILED',
    'COMPENSATION_FAILED', 'REQUIRES_ATTENTION', 'HOTEL_REPLACED', 'RECONCILED', 'IDEMPOTENT_REPLAY'].includes(e.type),
})))
const audit = computed(() => [...props.events].reverse().find((e) => e.type === 'AUDIT_PASSED' || e.type === 'AUDIT_FAILED'))
const dot = { info: 'bg-[#C6CAD0]', success: 'bg-[#00B92D]', warning: 'bg-[#FAA805]', error: 'bg-[#F52222]' } as const
</script>

<template>
  <div class="mx-4 mb-6 rounded-3xl border border-dashed border-[#C9BCF7] bg-[#FAF8FF] text-left overflow-hidden">
    <button class="w-full flex items-center gap-3 px-4 h-14 cursor-pointer" @click="open = !open">
      <FlaskConical :size="20" class="text-[#7A5AF8] shrink-0" />
      <div class="flex-1 min-w-0">
        <div class="text-[11px] uppercase font-medium text-[#7A5AF8] tracking-wide">Для жюри · что внутри</div>
        <div class="text-[14px] font-medium truncate">{{ scenario ? scenario.title : 'Без вброшенного сбоя' }}</div>
      </div>
      <ChevronDown :size="18" class="text-[#9299A2] transition-transform duration-300" :class="open && 'rotate-180'" />
    </button>
    <div class="grid transition-[grid-template-rows] duration-400 ease-out" :class="open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'">
      <div class="overflow-hidden">
        <div class="px-4 pb-4 space-y-3">
          <template v-if="scenario">
            <div class="text-[13px] leading-[18px]"><b>Что сломали.</b> {{ scenario.broke }}</div>
            <div class="text-[13px] leading-[18px]"><b>Правильная реакция.</b> {{ scenario.expect }}</div>
          </template>
          <div class="text-[11px] uppercase font-medium text-[#9299A2] pt-1">Журнал оркестратора — вживую</div>
          <TransitionGroup tag="div" name="ev" class="space-y-1.5">
            <div v-for="r in rows" :key="r.id" class="flex gap-2 text-[12px] leading-[16px] rounded-lg px-1.5 py-1" :class="r.key && 'bg-white shadow-[0_1px_4px_rgba(0,0,0,.06)]'">
              <span class="w-9 shrink-0 text-[#9299A2] tabular-nums text-right">{{ r.t.toFixed(1) }}с</span>
              <span class="size-1.5 rounded-full mt-[5px] shrink-0" :class="dot[r.level] ?? dot.info" />
              <span :class="r.key ? 'text-[#333] font-medium' : 'text-[#5B6068]'">{{ r.msg }}</span>
            </div>
          </TransitionGroup>
          <div v-if="audit" class="flex gap-2 rounded-2xl p-3 text-[12px] leading-[16px]" :class="audit.type === 'AUDIT_PASSED' ? 'bg-[#E9F8EE] text-[#0B6B2A]' : 'bg-[#FDECEC] text-[#B42318]'">
            <component :is="audit.type === 'AUDIT_PASSED' ? ShieldCheck : ShieldAlert" :size="18" class="shrink-0" />
            <span>{{ audit.message }}</span>
          </div>
          <div v-else class="text-[12px] text-[#9299A2]">Аудитор проверит заказ через несколько секунд после завершения.</div>
          <RouterLink :to="`/orders/${orderId}`" class="inline-block text-[13px] text-[#428BF9]">Полный журнал и граф саги →</RouterLink>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ev-enter-active { transition: all .35s cubic-bezier(.2, .8, .2, 1); }
.ev-enter-from { opacity: 0; transform: translateY(6px); }
</style>
