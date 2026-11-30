<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useWorkers } from '../stores/workers'
import { timeShort } from '../utils/format'

const props = defineProps<{ dark?: boolean; detailed?: boolean }>()
const store = useWorkers()
const { workers, online, alive, reachable } = storeToRefs(store)
let unsub: () => void = () => {}
onMounted(() => (unsub = store.subscribe()))
onBeforeUnmount(() => unsub())
const open = ref(false)
</script>

<template>
  <div class="relative" @mouseenter="open = true" @mouseleave="open = false">
    <div
      class="inline-flex items-center gap-2 rounded-full h-8 px-3 text-xs font-semibold whitespace-nowrap"
      :class="props.dark ? 'bg-white/5 text-zinc-200 border border-white/10' : 'bg-white text-ink border border-line'"
    >
      <span class="relative flex size-2.5">
        <span v-if="online" class="absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-60 animate-ping" />
        <span class="relative inline-flex size-2.5 rounded-full" :class="online ? 'bg-emerald-500' : reachable === false ? 'bg-zinc-400' : 'bg-red-500'" />
      </span>
      <span>Оркестратор</span>
      <span :class="online ? 'text-emerald-500' : 'text-red-500'">{{ online ? 'online' : 'offline' }}</span>
      <span v-if="online" class="opacity-60">· {{ alive.length }}</span>
    </div>

    <div v-if="detailed" class="mt-2 flex flex-wrap gap-1.5">
      <span
        v-for="w in workers" :key="w.worker_id"
        class="inline-flex items-center gap-1.5 rounded-lg px-2 h-6 text-[11px] font-mono"
        :class="w.alive ? (dark ? 'bg-emerald-500/10 text-emerald-300' : 'bg-emerald-50 text-emerald-700') : (dark ? 'bg-white/5 text-zinc-500 line-through' : 'bg-zinc-100 text-zinc-400 line-through')"
        :title="`запущен ${timeShort(w.started_at)}, последний сигнал ${timeShort(w.last_seen)}`"
      >
        {{ w.alive ? '●' : '○' }} {{ w.worker_id }} <span class="opacity-60">· {{ w.steps_done }} шаг.</span>
      </span>
      <span v-if="!workers.length" class="text-xs" :class="dark ? 'text-zinc-500' : 'text-muted'">
        {{ reachable === false ? 'API недоступно' : 'Нет зарегистрированных воркеров' }}
      </span>
    </div>

    <div
      v-else-if="open && workers.length"
      class="absolute right-0 top-10 z-50 w-72 rounded-2xl bg-ink text-white p-3 shadow-[var(--shadow-lift)] text-xs space-y-1.5"
    >
      <div class="text-white/50 font-medium mb-1">Воркеры оркестратора</div>
      <div v-for="w in workers" :key="w.worker_id" class="flex items-center justify-between gap-2 font-mono">
        <span :class="w.alive ? 'text-emerald-300' : 'text-zinc-500 line-through'">{{ w.alive ? '●' : '○' }} {{ w.worker_id }}</span>
        <span class="text-white/50">{{ w.steps_done }} шаг. · {{ timeShort(w.last_seen) }}</span>
      </div>
    </div>
  </div>
</template>
