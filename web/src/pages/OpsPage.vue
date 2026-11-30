<script setup lang="ts">
import { useAdmin } from '../stores/admin'
import AdminLock from '../components/AdminLock.vue'

const admin = useAdmin()
import { ref } from 'vue'
import { Headset, RotateCcw, CheckCheck, ExternalLink, PartyPopper, LoaderCircle, CircleAlert } from 'lucide-vue-next'
import { api, type Order } from '../api'
import { usePoll } from '../utils/poll'
import { useToasts } from '../stores/toast'
import { dateTime, humanDate, money } from '../utils/format'
import StatusBadge from '../components/StatusBadge.vue'
import StepIcon from '../components/StepIcon.vue'
import Money from '../components/Money.vue'

const toasts = useToasts()
const orders = ref<Order[] | null>(null)
const busy = ref<string | number | null>(null)

async function load() {
  try { orders.value = await api.attention() } catch (e) { toasts.error('Не удалось загрузить очередь', e); if (!orders.value) orders.value = [] }
}
usePoll(load, 2000)

async function act(stepId: string | number, kind: 'retry' | 'resolve') {
  if (kind === 'resolve' && !confirm('Подтвердите: бронь отменена у поставщика вручную?')) return
  busy.value = stepId
  try {
    if (kind === 'retry') { await api.retryCancel(stepId); toasts.info('Повторная отмена запущена') }
    else { await api.markResolved(stepId); toasts.success('Отмечено как отменённое вручную') }
    await load()
  } catch (e) { toasts.error('Действие не выполнено', e) } finally { busy.value = null }
}
</script>

<template>
  <div class="max-w-[1100px] mx-auto px-4 lg:px-6 py-6">
    <h1 class="text-3xl font-extrabold tracking-tight flex items-center gap-3"><Headset :size="28" /> Ручной разбор</h1>
    <p class="text-muted mt-1">Заказы, где автоматическая отмена у поставщика не прошла после всех повторов. Деньги клиента не списаны, но бронь могла остаться.</p>

    <div v-if="orders === null" class="mt-6 space-y-3"><div class="skeleton h-40" /><div class="skeleton h-40" /></div>

    <div v-else-if="!orders.length" class="mt-6 card p-12 text-center">
      <div class="mx-auto grid place-items-center size-16 rounded-3xl bg-emerald-50 text-emerald-500"><PartyPopper :size="30" /></div>
      <div class="text-2xl font-bold mt-4">Ручной разбор не требуется</div>
      <p class="text-muted mt-1">Все компенсации прошли автоматически.</p>
    </div>

    <TransitionGroup v-else name="list" tag="div" class="mt-6 space-y-4">
      <div v-for="o in orders" :key="o.id" class="card p-5">
        <div class="flex flex-wrap items-center gap-3">
          <RouterLink :to="`/orders/${o.id}`" class="font-mono font-semibold hover:underline inline-flex items-center gap-1">#{{ o.id.slice(0, 8) }} <ExternalLink :size="13" /></RouterLink>
          <StatusBadge :status="o.status" />
          <span class="text-sm text-muted">{{ o.trip.from_name ?? o.trip.from }} → {{ o.trip.to_name ?? o.trip.to }}, {{ humanDate(o.trip.date_from) }}</span>
          <span class="ml-auto text-sm text-muted">создан {{ dateTime(o.created_at) }} · <Money :value="o.total_amount" /></span>
        </div>
        <div v-if="o.failure_reason" class="mt-2 text-sm text-muted">{{ o.failure_reason }}</div>

        <div class="mt-4 space-y-2">
          <div v-for="s in o.steps.filter((x) => x.status === 'COMPENSATION_FAILED')" :key="s.id" class="rounded-2xl bg-red-50 border border-red-100 p-3 flex flex-wrap items-center gap-3">
            <span class="grid place-items-center size-10 rounded-2xl bg-white text-red-500"><StepIcon :type="s.type" /></span>
            <div class="min-w-0 flex-1">
              <div class="font-semibold flex items-center gap-1.5">{{ s.label }} <CircleAlert :size="14" class="text-red-500" /></div>
              <div class="text-xs text-muted">{{ s.title }} · {{ s.supplier }}<span v-if="s.supplier_ref" class="font-mono"> · № {{ s.supplier_ref }}</span> · {{ money(s.price) }}</div>
              <div class="text-xs text-red-600 mt-0.5">попыток отмены {{ s.comp_attempts }}<span v-if="s.last_error"> · {{ s.last_error }}</span></div>
            </div>
            <AdminLock v-if="!admin.admin" text="Действия оператора — после входа" />
            <div v-else class="flex flex-wrap gap-2">
              <button class="btn btn-sm btn-dark" :disabled="busy === s.id" @click="act(s.id, 'retry')">
                <LoaderCircle v-if="busy === s.id" :size="14" class="animate-spin" /><RotateCcw v-else :size="14" /> Повторить отмену
              </button>
              <button class="btn btn-sm btn-ghost !bg-white border border-line" :disabled="busy === s.id" @click="act(s.id, 'resolve')"><CheckCheck :size="14" /> Отменено вручную у поставщика</button>
            </div>
          </div>
          <div v-if="!o.steps.some((x) => x.status === 'COMPENSATION_FAILED')" class="text-sm text-muted">Проблемных шагов нет — заказ скоро уйдёт из очереди.</div>
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>
