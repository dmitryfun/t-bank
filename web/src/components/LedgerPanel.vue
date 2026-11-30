<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronDown, ArrowRight } from 'lucide-vue-next'
import type { Ledger } from '../api'
import { money, timeMs } from '../utils/format'
import SupplierIcon from './SupplierIcon.vue'

const props = defineProps<{ ledger: Ledger | null; names?: Record<string, string> }>()
const showReq = ref(false)

const summary = computed(() => Object.entries(props.ledger?.summary ?? {}).map(([code, s]) => ({ code, ...s })))
const bookings = computed(() => props.ledger?.bookings ?? [])
const requests = computed(() => [...(props.ledger?.requests ?? [])].sort((a, b) => a.id - b.id))
const name = (c: string) => props.names?.[c] ?? c

const statusCls = (s: string) => {
  const u = s.toUpperCase()
  if (/CANCEL/.test(u)) return 'bg-violet-500/15 text-violet-300'
  if (/CONFIRM|ISSUED|ACTIVE|HELD|BOOKED|CAPTURED/.test(u)) return 'bg-emerald-500/15 text-emerald-300'
  if (/FAIL|REJECT/.test(u)) return 'bg-red-500/15 text-red-300'
  return 'bg-white/10 text-zinc-300'
}
const httpCls = (c: number) => (c >= 200 && c < 300 ? 'text-emerald-300' : c === 0 || c >= 500 ? 'text-orange-300' : 'text-red-300')
</script>

<template>
  <div>
    <div v-if="!ledger" class="text-zinc-500 text-sm py-4">Имитатор поставщиков недоступен…</div>
    <template v-else>
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2">
        <div v-for="s in summary" :key="s.code" class="rounded-2xl bg-white/5 border border-white/10 p-3">
          <div class="flex items-center gap-2 text-sm font-semibold text-zinc-100">
            <SupplierIcon :code="s.code" :size="15" /> <span class="truncate">{{ name(s.code) }}</span>
          </div>
          <div class="mt-2 flex items-center gap-2">
            <div class="text-center">
              <div class="text-2xl font-extrabold tnum text-white leading-none">{{ s.book_requests }}</div>
              <div class="text-[10px] text-zinc-400 mt-1">запросов на бронь</div>
            </div>
            <ArrowRight :size="18" class="text-ty shrink-0" />
            <div class="text-center">
              <div class="text-2xl font-extrabold tnum leading-none" :class="s.bookings > 1 ? 'text-red-400' : 'text-emerald-300'">{{ s.bookings }}</div>
              <div class="text-[10px] text-zinc-400 mt-1">{{ s.bookings === 1 ? 'бронь' : 'броней' }}</div>
            </div>
            <div class="ml-auto text-right text-[11px] text-zinc-400 leading-tight">
              активных <b class="text-zinc-100">{{ s.active }}</b><br />всего вызовов {{ s.requests }}
            </div>
          </div>
        </div>
        <div v-if="!summary.length" class="text-zinc-500 text-sm">Обращений к поставщикам ещё не было</div>
      </div>

      <div v-if="bookings.length" class="mt-3 overflow-x-auto">
        <table class="w-full text-[12px]">
          <thead class="text-zinc-500 text-left">
            <tr><th class="font-medium py-1.5 pr-3">Бронь</th><th class="font-medium pr-3">Поставщик</th><th class="font-medium pr-3">Статус</th><th class="font-medium pr-3 text-right">Сумма</th><th class="font-medium text-right">Штраф / списано</th></tr>
          </thead>
          <tbody>
            <tr v-for="b in bookings" :key="b.booking_id" class="border-t border-white/5">
              <td class="py-1.5 pr-3 font-mono text-zinc-200">{{ b.booking_id }}</td>
              <td class="pr-3 text-zinc-300">{{ name(b.supplier) }}</td>
              <td class="pr-3"><span class="rounded-md px-1.5 py-0.5 text-[11px] font-semibold" :class="statusCls(b.status)">{{ b.status }}</span></td>
              <td class="pr-3 text-right tnum text-zinc-200">{{ money(b.amount) }}</td>
              <td class="text-right tnum" :class="b.penalty ? 'text-red-300' : 'text-zinc-400'">{{ money(b.penalty) }} / {{ money(b.charged) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <button class="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-zinc-400 hover:text-white cursor-pointer" @click="showReq = !showReq">
        <ChevronDown :size="14" class="transition" :class="showReq ? 'rotate-180' : ''" />
        Запросы к поставщикам ({{ requests.length }})
      </button>
      <div v-if="showReq" class="mt-2 max-h-64 overflow-y-auto font-mono text-[11px]">
        <div v-for="r in requests" :key="r.id" class="flex gap-2 py-0.5 border-t border-white/5">
          <span class="text-zinc-500 shrink-0">{{ timeMs(r.created_at) }}</span>
          <span class="text-zinc-300 shrink-0 w-24 truncate">{{ name(r.supplier) }}</span>
          <span class="text-ty shrink-0 w-20">{{ r.op }}</span>
          <span class="text-zinc-400 shrink-0 w-20 truncate">{{ r.mode }}</span>
          <span class="shrink-0 w-8" :class="httpCls(r.http_status)">{{ r.http_status || '—' }}</span>
          <span class="text-zinc-400 min-w-0 break-words">{{ r.note }}<span v-if="r.booking_id" class="text-zinc-500"> · {{ r.booking_id }}</span></span>
        </div>
      </div>
    </template>
  </div>
</template>
