<script setup lang="ts">
import { useAdmin } from '../stores/admin'
import AdminLock from '../components/AdminLock.vue'
import { computed, reactive, ref } from 'vue'
import { ShieldCheck, ShieldAlert, Copy, Unlink, Search, RefreshCw, Timer, Play, LoaderCircle, LayoutDashboard, ExternalLink } from 'lucide-vue-next'
import { api, type ChaosRun, type Order, type Stats } from '../api'
import { usePoll } from '../utils/poll'
import { useToasts } from '../stores/toast'
import { dateTime, ORDER_STATUS, plural } from '../utils/format'
import StatusBadge from '../components/StatusBadge.vue'
import Money from '../components/Money.vue'

const toasts = useToasts()
const stats = ref<Stats | null>(null)
const orders = ref<Order[]>([])
const run = ref<ChaosRun | null>(null)
const admin = useAdmin()
const form = reactive({ n: 30, probability: 0.3, crash_every_s: 20 })
const starting = ref(false)

usePoll(async () => {
  try {
    const [s, o] = await Promise.all([api.stats(), api.orders(30)])
    stats.value = s
    orders.value = Array.isArray(o) ? o : []
  } catch (e) { toasts.error('Метрики недоступны', e) }
}, 2000)
usePoll(async () => { try { run.value = await api.chaosRun() } catch { /* нет прогона */ } }, 1500)

const statusOrder = ['PROCESSING', 'AWAITING_CUSTOMER', 'CONFIRMED', 'COMPENSATING', 'CANCELLED', 'REQUIRES_ATTENTION'] as const
const statusAccent: Record<string, string> = {
  PROCESSING: 'bg-ty', AWAITING_CUSTOMER: 'bg-orange-400', CONFIRMED: 'bg-emerald-500', COMPENSATING: 'bg-violet-500', CANCELLED: 'bg-zinc-400', REQUIRES_ATTENTION: 'bg-red-500',
}
const progress = computed(() => {
  const r = run.value
  if (!r || !r.total) return 0
  return Math.round((r.finished / r.total) * 100)
})

async function startRun() {
  starting.value = true
  try {
    await api.startChaosRun({ n: Number(form.n) || 30, probability: Number(form.probability) || 0, crash_every_s: Number(form.crash_every_s) || 0 })
    toasts.success('Хаос-прогон запущен', `${form.n} заказов, вероятность сбоя ${form.probability}`)
    run.value = await api.chaosRun().catch(() => run.value)
  } catch (e) { toasts.error('Не удалось запустить прогон', e) } finally { starting.value = false }
}
</script>

<template>
  <div class="max-w-[1300px] mx-auto px-4 lg:px-6 py-6 space-y-6">
    <div>
      <h1 class="text-3xl font-extrabold tracking-tight flex items-center gap-3"><LayoutDashboard :size="28" /> Заказы и метрики</h1>
      <p class="text-muted mt-1">Всего заказов: <b class="text-ink">{{ stats?.total ?? '—' }}</b></p>
    </div>

    <!-- statuses -->
    <section class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
      <div v-for="s in statusOrder" :key="s" class="card p-4 relative overflow-hidden">
        <span class="absolute left-0 top-0 bottom-0 w-1.5" :class="statusAccent[s]" />
        <div class="text-xs text-muted font-medium">{{ ORDER_STATUS[s].label }}</div>
        <div class="text-3xl font-extrabold tnum mt-1">{{ stats?.orders_by_status?.[s] ?? 0 }}</div>
      </div>
    </section>

    <div class="grid lg:grid-cols-[1.3fr_1fr] gap-6 items-start">
      <!-- invariants -->
      <section class="card p-5">
        <h2 class="text-lg font-bold">Проверка инвариантов</h2>
        <p class="text-xs text-muted">Сверяем заказы с бухгалтерией поставщиков: у каждого шага не больше одной активной брони, у отменённых заказов — ни одной.</p>
        <div v-if="stats" class="mt-4">
          <div v-if="stats.invariants.ok" class="rounded-3xl bg-emerald-500 text-white p-5 flex items-center gap-4">
            <ShieldCheck :size="40" class="shrink-0" />
            <div>
              <div class="text-2xl font-extrabold tracking-tight">0 дублей, 0 потерянных броней</div>
              <div class="text-white/80 text-sm">проверено {{ stats.invariants.checked }} {{ plural(stats.invariants.checked, 'заказ', 'заказа', 'заказов') }}, нарушений нет</div>
            </div>
          </div>
          <div v-else class="rounded-3xl bg-red-500 text-white p-5">
            <div class="flex items-center gap-3"><ShieldAlert :size="32" /><div class="text-xl font-extrabold">Нарушений: {{ stats.invariants.violations.length }}</div></div>
            <ul class="mt-3 space-y-1 text-sm max-h-48 overflow-y-auto">
              <li v-for="(v, i) in stats.invariants.violations" :key="i"><RouterLink :to="`/orders/${v.order_id}`" class="font-mono underline">#{{ String(v.order_id).slice(0, 8) }}</RouterLink> — {{ v.message }}</li>
            </ul>
          </div>

          <div class="mt-4 grid grid-cols-2 sm:grid-cols-3 gap-3">
            <div class="rounded-2xl bg-bg p-3"><div class="text-xs text-muted flex items-center gap-1.5"><Copy :size="13" /> Дубли броней</div><div class="text-2xl font-bold tnum" :class="stats.invariants.duplicates ? 'text-red-600' : ''">{{ stats.invariants.duplicates }}</div></div>
            <div class="rounded-2xl bg-bg p-3"><div class="text-xs text-muted flex items-center gap-1.5"><Unlink :size="13" /> Брони-сироты</div><div class="text-2xl font-bold tnum" :class="stats.invariants.orphans ? 'text-red-600' : ''">{{ stats.invariants.orphans }}</div></div>
            <div class="rounded-2xl bg-bg p-3"><div class="text-xs text-muted flex items-center gap-1.5"><Timer :size="13" /> Среднее до подтверждения</div><div class="text-2xl font-bold tnum">{{ stats.avg_confirm_seconds === null ? '—' : `${stats.avg_confirm_seconds.toFixed(1)} с` }}</div></div>
            <div class="rounded-2xl bg-bg p-3 col-span-2 sm:col-span-1"><div class="text-xs text-muted flex items-center gap-1.5"><Search :size="13" /> Разрешено проверкой статуса</div><div class="text-2xl font-bold tnum">{{ stats.unknown_resolved }}</div><div class="text-[11px] text-muted">неоднозначных ответов (таймаут/5xx)</div></div>
            <div class="rounded-2xl bg-bg p-3 col-span-2"><div class="text-xs text-muted flex items-center gap-1.5"><RefreshCw :size="13" /> Подхвачено после падения</div><div class="text-2xl font-bold tnum">{{ stats.takeovers }}</div><div class="text-[11px] text-muted">шагов подхвачено другим воркером после падения</div></div>
          </div>
        </div>
        <div v-else class="mt-4 skeleton h-40" />
      </section>

      <!-- chaos run -->
      <section class="dark-panel p-5">
        <h2 class="text-lg font-bold">Хаос-прогон</h2>
        <p class="text-xs text-zinc-400">Создаём пачку заказов при случайных сбоях поставщиков и периодическом падении воркера — потом смотрим на инварианты.</p>
        <div v-if="!admin.admin" class="mt-4"><AdminLock dark text="Запуск прогона — после входа" /></div>
        <form v-else class="mt-4 grid grid-cols-3 gap-2" @submit.prevent="startRun">
          <label class="text-xs text-zinc-400">Заказов<input v-model.number="form.n" type="number" min="1" max="500" class="mt-1 w-full h-11 rounded-xl bg-white/5 border border-white/10 px-3 text-white outline-none tnum" /></label>
          <label class="text-xs text-zinc-400">Вероятность сбоя<input v-model.number="form.probability" type="number" min="0" max="1" step="0.05" class="mt-1 w-full h-11 rounded-xl bg-white/5 border border-white/10 px-3 text-white outline-none tnum" /></label>
          <label class="text-xs text-zinc-400">Падать каждые, с<input v-model.number="form.crash_every_s" type="number" min="0" class="mt-1 w-full h-11 rounded-xl bg-white/5 border border-white/10 px-3 text-white outline-none tnum" /></label>
          <button class="col-span-3 btn btn-primary mt-1" :disabled="starting || run?.running">
            <LoaderCircle v-if="starting || run?.running" :size="18" class="animate-spin" /><Play v-else :size="18" />
            {{ run?.running ? 'Идёт прогон…' : 'Запустить прогон' }}
          </button>
        </form>
        <div v-if="run && run.total" class="mt-4">
          <div class="flex justify-between text-xs text-zinc-400 mb-1.5"><span>создано {{ run.created }} / {{ run.total }} · завершено {{ run.finished }}</span><span class="tnum">{{ progress }}%</span></div>
          <div class="h-2.5 rounded-full bg-white/10 overflow-hidden">
            <div class="h-full bg-ty rounded-full transition-all duration-500" :style="{ width: `${progress}%` }" />
          </div>
          <div class="text-[11px] text-zinc-500 mt-1.5">начат {{ dateTime(run.started_at) }}<span v-if="run.finished_at"> · закончен {{ dateTime(run.finished_at) }}</span></div>
        </div>
      </section>
    </div>

    <!-- orders -->
    <section class="card p-5">
      <h2 class="text-lg font-bold mb-3">Последние заказы</h2>
      <div class="overflow-x-auto">
        <table class="w-full text-sm min-w-[720px]">
          <thead class="text-left text-xs text-muted"><tr><th class="py-2 font-medium">Заказ</th><th class="font-medium">Маршрут</th><th class="font-medium">Статус</th><th class="font-medium">Клиент видит</th><th class="font-medium text-right">Сумма</th><th class="font-medium text-right">Создан</th></tr></thead>
          <tbody>
            <tr v-for="o in orders" :key="o.id" class="border-t border-line hover:bg-bg/60">
              <td class="py-2.5"><RouterLink :to="`/orders/${o.id}`" class="font-mono font-semibold hover:underline inline-flex items-center gap-1">#{{ o.id.slice(0, 8) }}<ExternalLink :size="12" class="text-muted" /></RouterLink></td>
              <td>{{ o.trip?.from_name ?? o.trip?.from }} → {{ o.trip?.to_name ?? o.trip?.to }}</td>
              <td><StatusBadge :status="o.status" /></td>
              <td class="text-muted truncate max-w-[260px]">{{ o.client_status?.title }}</td>
              <td class="text-right font-semibold"><Money :value="o.total_amount" /></td>
              <td class="text-right text-muted">{{ dateTime(o.created_at) }}</td>
            </tr>
            <tr v-if="!orders.length"><td colspan="6" class="py-8 text-center text-muted">Заказов пока нет. <RouterLink to="/console" class="text-ink underline">Собрать поездку</RouterLink></td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
