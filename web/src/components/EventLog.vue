<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import type { OrderEvent } from '../api'
import { timeMs } from '../utils/format'

const props = defineProps<{ events: OrderEvent[]; height?: string; showOrder?: boolean }>()
const box = ref<HTMLElement | null>(null)
const stick = ref(true)

function onScroll() {
  const el = box.value
  if (!el) return
  stick.value = el.scrollHeight - el.scrollTop - el.clientHeight < 40
}
watch(() => props.events.length, async () => {
  if (!stick.value) return
  await nextTick()
  box.value?.scrollTo({ top: box.value.scrollHeight, behavior: 'smooth' })
})

const levelCls: Record<string, string> = {
  info: 'text-zinc-300',
  success: 'text-emerald-300',
  warning: 'text-orange-300',
  error: 'text-red-300',
}
const levelDot: Record<string, string> = {
  info: 'bg-sky-400', success: 'bg-emerald-400', warning: 'bg-orange-400', error: 'bg-red-500',
}
</script>

<template>
  <div ref="box" class="overflow-y-auto font-mono text-[12px] leading-relaxed" :style="{ height: height ?? '320px' }" @scroll="onScroll">
    <TransitionGroup name="list" tag="div" class="space-y-0.5">
      <div v-for="e in events" :key="e.id" class="flex gap-2 items-start rounded-lg px-2 py-1 hover:bg-white/5">
        <span class="text-zinc-500 shrink-0 tnum">{{ timeMs(e.created_at) }}</span>
        <span class="size-1.5 rounded-full mt-[7px] shrink-0" :class="levelDot[e.level] ?? 'bg-zinc-500'" />
        <span v-if="e.step_type" class="shrink-0 rounded px-1.5 bg-white/10 text-zinc-200 text-[10.5px] font-semibold mt-px">{{ e.step_type }}</span>
        <span class="min-w-0 flex-1 break-words" :class="levelCls[e.level] ?? 'text-zinc-300'">
          <RouterLink v-if="showOrder" :to="`/orders/${e.order_id}`" class="text-zinc-500 hover:text-ty mr-1">#{{ String(e.order_id).slice(0, 8) }}</RouterLink>
          {{ e.message }}
        </span>
        <span class="shrink-0 text-[10.5px] text-zinc-600 hidden md:inline">{{ e.actor }}</span>
      </div>
    </TransitionGroup>
    <div v-if="!events.length" class="text-zinc-500 px-2 py-4">Событий пока нет…</div>
  </div>
</template>
