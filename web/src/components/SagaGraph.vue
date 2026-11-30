<script setup lang="ts">
import { computed } from 'vue'
import { Check, X, RotateCcw, CircleAlert, LoaderCircle, Search, Clock, Minus, ChevronRight, Lock } from 'lucide-vue-next'
import type { Step } from '../api'
import { STEP_STATUS, money } from '../utils/format'
import StepIcon from './StepIcon.vue'

const props = defineProps<{ steps: Step[] }>()

interface Column { type: string; seq: number; items: (Step & { replaced: boolean })[] }

const columns = computed<Column[]>(() => {
  const by = new Map<string, Step[]>()
  for (const s of props.steps) {
    const arr = by.get(s.type) ?? []
    arr.push(s)
    by.set(s.type, arr)
  }
  const cols: Column[] = []
  for (const [type, arr] of by) {
    arr.sort((a, b) => a.revision - b.revision || a.seq - b.seq)
    const maxRev = Math.max(...arr.map((s) => s.revision))
    cols.push({
      type,
      seq: Math.min(...arr.map((s) => s.seq)),
      items: arr.map((s) => ({ ...s, replaced: s.revision < maxRev || (s.abandoned && arr.length > 1) })),
    })
  }
  return cols.sort((a, b) => a.seq - b.seq)
})

const statusIcon: Record<string, unknown> = {
  WAITING: Clock, PENDING: Clock, IN_PROGRESS: LoaderCircle, UNKNOWN: Search, CONFIRMED: Check, FAILED: X,
  COMPENSATING: LoaderCircle, COMPENSATED: RotateCcw, COMPENSATION_FAILED: CircleAlert, SKIPPED: Minus,
}
const spinning = (s: string) => s === 'IN_PROGRESS' || s === 'COMPENSATING'
</script>

<template>
  <div class="overflow-x-auto -mx-1 px-1 pb-2">
    <div class="flex items-stretch gap-0 min-w-max">
      <template v-for="(col, ci) in columns" :key="col.type">
        <div class="flex flex-col gap-2 w-[178px]">
          <div
            v-for="s in col.items" :key="s.id"
            class="relative rounded-2xl border p-3 transition-all duration-500"
            :class="[STEP_STATUS[s.status]?.card, s.replaced ? 'opacity-45 scale-[.97] saturate-50' : '', STEP_STATUS[s.status]?.pulse && !s.replaced ? 'animate-pulse-ring' : '']"
            :style="STEP_STATUS[s.status]?.ring ? { '--ring': STEP_STATUS[s.status].ring } : {}"
          >
            <span v-if="s.revision > 0 && !s.replaced" class="absolute -top-2 right-3 rounded-full bg-ty text-ink text-[10px] font-bold px-2 h-4 leading-4 uppercase tracking-wide">замена</span>
            <span v-if="s.replaced" class="absolute -top-2 right-3 rounded-full bg-zinc-700 text-zinc-300 text-[10px] font-bold px-2 h-4 leading-4">rev.{{ s.revision }}</span>

            <div class="flex items-center gap-2">
              <span class="grid place-items-center size-8 rounded-xl bg-white/10 text-white shrink-0"><StepIcon :type="s.type" :size="16" /></span>
              <div class="min-w-0">
                <div class="text-[13px] font-semibold text-white leading-tight truncate">{{ s.label }}</div>
                <div class="text-[11px] text-zinc-400 truncate" :title="s.title">{{ s.title || s.supplier }}</div>
              </div>
            </div>

            <div class="mt-2.5 flex items-center gap-1.5 text-xs font-semibold" :class="STEP_STATUS[s.status]?.text">
              <component :is="statusIcon[s.status]" :size="14" :stroke-width="2.6" :class="spinning(s.status) ? 'animate-spin' : ''" />
              <span>{{ STEP_STATUS[s.status]?.label ?? s.status }}</span>
              <Lock v-if="s.locked_by" :size="11" class="ml-auto text-zinc-500" :title="`захвачен ${s.locked_by}`" />
            </div>

            <div class="mt-2 space-y-0.5 font-mono text-[10.5px] text-zinc-400 leading-snug">
              <div v-if="s.supplier_ref" class="truncate text-zinc-300" :title="s.supplier_ref">№ {{ s.supplier_ref }}</div>
              <div class="flex gap-2">
                <span>попыток {{ s.attempts }}</span>
                <span v-if="s.comp_attempts">· отмен {{ s.comp_attempts }}</span>
                <span v-if="s.price" class="ml-auto">{{ money(s.price) }}</span>
              </div>
              <div v-if="s.penalty" class="text-red-300">штраф {{ money(s.penalty) }}</div>
              <div v-if="s.last_error" class="text-red-300/80 line-clamp-2 break-words" :title="s.last_error">{{ s.last_error }}</div>
              <div v-if="!s.critical" class="text-zinc-500">некритичный</div>
            </div>
          </div>
        </div>
        <div v-if="ci < columns.length - 1" class="flex items-center px-1 text-zinc-600 self-start mt-9">
          <ChevronRight :size="18" />
        </div>
      </template>
      <div v-if="!columns.length" class="text-zinc-500 text-sm py-6">Шаги ещё не созданы…</div>
    </div>
  </div>
</template>
