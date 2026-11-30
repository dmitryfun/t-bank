<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  LoaderCircle, CircleCheck, CircleX, TriangleAlert, Info, Hourglass, Star, MapPin, Lock, Wallet, Receipt,
  Cpu, ScrollText, BookOpen, ArrowLeft, Copy, Check, X, RotateCcw, Search, Clock, Minus, CircleAlert,
} from 'lucide-vue-next'
import { api, sim, ApiError, type Ledger, type Order, type OrderEvent, type Step, type ClientStatus } from '../api'
import { usePoll } from '../utils/poll'
import { throttle, useLive } from '../utils/live'
import { humanDate, plural, TONE, money } from '../utils/format'
import { useToasts } from '../stores/toast'
import SagaGraph from '../components/SagaGraph.vue'
import EventLog from '../components/EventLog.vue'
import LedgerPanel from '../components/LedgerPanel.vue'
import WorkerIndicator from '../components/WorkerIndicator.vue'
import CrashButton from '../components/CrashButton.vue'
import StatusBadge from '../components/StatusBadge.vue'
import StepIcon from '../components/StepIcon.vue'
import Money from '../components/Money.vue'
import Countdown from '../components/Countdown.vue'

const props = defineProps<{ id: string }>()
const toasts = useToasts()

const order = ref<Order | null>(null)
const notFound = ref(false)
const events = ref<OrderEvent[]>([])
const ledger = ref<Ledger | null>(null)
const supplierNames = ref<Record<string, string>>({})
const acting = ref(false)
let lastEventId = 0

watch(() => props.id, () => { order.value = null; events.value = []; ledger.value = null; lastEventId = 0; notFound.value = false })

async function loadOrder() {
  try {
    order.value = await api.order(props.id)
    notFound.value = false
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound.value = true
    else toasts.error('Нет связи с сервером', e)
  }
}
async function loadEvents() {
  try {
    const fresh = await api.orderEvents(props.id, lastEventId)
    if (Array.isArray(fresh) && fresh.length) {
      const known = new Set(events.value.map((e) => e.id))
      const add = fresh.filter((e) => !known.has(e.id))
      events.value = [...events.value, ...add].sort((a, b) => a.id - b.id)
      lastEventId = Math.max(lastEventId, ...fresh.map((e) => e.id))
    }
  } catch { /* тост уже показан loadOrder */ }
}
async function loadLedger() {
  try { ledger.value = await sim.ledger(props.id) } catch { ledger.value = null }
}

// Живой канал: сервер пушит события заказа по WebSocket сразу после записи в БД.
// По каждому событию перечитываем снимок заказа; редкий опрос остаётся страховкой на случай обрыва.
const refreshOrder = throttle(() => { loadOrder() }, 150)
const refreshLedger = throttle(() => { loadLedger() }, 400)
const live = useLive({
  order: () => props.id,
  onOpen: () => { loadOrder(); loadEvents(); loadLedger() },
  onEvent: (e) => {
    if (!events.value.some((x) => x.id === e.id)) {
      events.value = [...events.value, e].sort((a, b) => a.id - b.id)
      lastEventId = Math.max(lastEventId, e.id)
    }
    refreshOrder()
  },
  onSupplier: () => refreshLedger(),
})
watch(() => props.id, () => live.restart())
usePoll(() => (live.connected.value ? Promise.resolve() : Promise.all([loadOrder(), loadEvents()])), 1500)
usePoll(() => Promise.all([loadOrder(), loadEvents(), loadLedger()]), 8000)
onMounted(async () => {
  try {
    const m = await sim.meta()
    supplierNames.value = Object.fromEntries((m.suppliers ?? []).map((s) => [s.code, s.name]))
  } catch { /* необязательно */ }
})

const tone = computed(() => order.value?.client_status?.tone ?? 'neutral')
const toneIcon = computed(() => ({ progress: LoaderCircle, success: CircleCheck, warning: Hourglass, danger: CircleX, neutral: Info })[tone.value] ?? Info)

const CLIENT_TYPES = ['FLIGHT', 'HOTEL', 'TRANSFER', 'INSURANCE']
/** Для клиента — только последняя ревизия каждого компонента поездки. */
const clientSteps = computed(() => {
  const by = new Map<string, Step>()
  for (const s of [...(order.value?.steps ?? [])].sort((a, b) => a.revision - b.revision)) {
    if (CLIENT_TYPES.includes(s.type)) by.set(s.type, s)
  }
  return [...by.values()].sort((a, b) => a.seq - b.seq)
})
const sortedSteps = computed(() => [...(order.value?.steps ?? [])].sort((a, b) => a.seq - b.seq || a.revision - b.revision))

function clientText(s: Step): string {
  const cs = s.client_status as string | ClientStatus | undefined
  if (!cs) return ''
  return typeof cs === 'string' ? cs : cs.title
}
const clientStepIcon: Record<string, { icon: unknown; cls: string }> = {
  WAITING: { icon: Clock, cls: 'text-zinc-400' },
  PENDING: { icon: Clock, cls: 'text-zinc-400' },
  IN_PROGRESS: { icon: LoaderCircle, cls: 'text-ink animate-spin' },
  UNKNOWN: { icon: Search, cls: 'text-orange-500' },
  CONFIRMED: { icon: Check, cls: 'text-emerald-500' },
  FAILED: { icon: X, cls: 'text-red-500' },
  COMPENSATING: { icon: LoaderCircle, cls: 'text-violet-500 animate-spin' },
  COMPENSATED: { icon: RotateCcw, cls: 'text-violet-500' },
  COMPENSATION_FAILED: { icon: CircleAlert, cls: 'text-red-500' },
  SKIPPED: { icon: Minus, cls: 'text-zinc-400' },
}

const canCancel = computed(() => order.value && ['PROCESSING', 'AWAITING_CUSTOMER'].includes(order.value.status))
const awaiting = computed(() => order.value?.status === 'AWAITING_CUSTOMER' && order.value.offer)

async function decide(accept: boolean) {
  acting.value = true
  try {
    await api.decision(props.id, accept)
    toasts.success(accept ? 'Бронируем замену' : 'Отменяем поездку', accept ? 'Оформим новую гостиницу и продолжим' : 'Уже сделанные брони отменим, холд снимем')
    loadOrder()
  } catch (e) { toasts.error('Не удалось отправить решение', e) } finally { acting.value = false }
}
async function cancelOrder() {
  if (!confirm('Отменить заказ? Уже сделанные брони будут отменены.')) return
  acting.value = true
  try { await api.cancel(props.id); toasts.info('Отмена запущена', 'Отменяем брони в обратном порядке'); loadOrder() }
  catch (e) { toasts.error('Не удалось отменить', e) } finally { acting.value = false }
}

const copied = ref(false)
function copyKey() {
  if (!order.value) return
  navigator.clipboard?.writeText(order.value.idempotency_key)
  copied.value = true
  setTimeout(() => (copied.value = false), 1200)
}
</script>

<template>
  <div class="max-w-[1480px] mx-auto px-4 lg:px-6 py-6">
    <div class="flex items-center gap-3 mb-4 flex-wrap">
      <RouterLink to="/dashboard" class="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft :size="16" /> Все заказы</RouterLink>
      <h1 class="text-xl font-bold">Заказ <span class="font-mono text-base text-muted">#{{ id.slice(0, 8) }}</span></h1>
      <StatusBadge v-if="order" :status="order.status" />
      <button v-if="order" class="ml-auto inline-flex items-center gap-1.5 text-xs font-mono text-muted hover:text-ink cursor-pointer" title="Idempotency-Key запроса создания" @click="copyKey">
        <component :is="copied ? Check : Copy" :size="13" /> key {{ order.idempotency_key?.slice(0, 13) }}…
      </button>
    </div>

    <div v-if="notFound" class="card p-10 text-center">
      <div class="text-2xl font-bold">Заказ не найден</div>
      <p class="text-muted mt-2">Возможно, демо было сброшено.</p>
      <RouterLink to="/console" class="btn btn-primary mt-5">Собрать новую поездку</RouterLink>
    </div>

    <div v-else class="grid xl:grid-cols-[400px_1fr] gap-6 items-start">
      <!-- ================= Клиентский экран ================= -->
      <section class="xl:sticky xl:top-20">
        <div class="text-xs font-semibold uppercase tracking-wider text-muted mb-2 px-1">Экран клиента</div>
        <div class="mx-auto max-w-[400px] rounded-[44px] bg-ink p-2.5 shadow-[var(--shadow-lift)]">
          <div class="relative rounded-[36px] bg-bg overflow-hidden min-h-[680px]">
            <div class="h-7 flex items-center justify-center"><span class="w-24 h-5 rounded-full bg-ink" /></div>

            <div v-if="!order" class="p-4 space-y-3"><div class="skeleton h-36" /><div class="skeleton h-48" /><div class="skeleton h-24" /></div>

            <div v-else class="p-3.5 pt-2 space-y-3">
              <!-- Статус -->
              <div class="rounded-3xl p-5 transition-colors duration-500" :class="[TONE[tone].bg, TONE[tone].fg]">
                <div class="flex items-start gap-3">
                  <span class="grid place-items-center size-11 rounded-2xl bg-black/10 shrink-0" :class="tone === 'progress' ? 'animate-pulse-ring' : ''" :style="{ '--ring': TONE[tone].ring }">
                    <component :is="toneIcon" :size="24" :class="tone === 'progress' ? 'animate-spin' : ''" />
                  </span>
                  <div class="min-w-0">
                    <div class="text-[22px] font-extrabold leading-tight tracking-tight">{{ order.client_status?.title }}</div>
                    <div v-if="order.client_status?.subtitle" class="text-sm mt-1 opacity-80">{{ order.client_status.subtitle }}</div>
                  </div>
                </div>
                <div class="mt-4 text-sm font-medium opacity-90">
                  {{ order.trip.from_name ?? order.trip.from }} → {{ order.trip.to_name ?? order.trip.to }}
                  <span class="opacity-70">· {{ humanDate(order.trip.date_from) }} — {{ humanDate(order.trip.date_to) }} · {{ order.trip.travelers }} {{ plural(order.trip.travelers, 'чел.', 'чел.', 'чел.') }}</span>
                </div>
              </div>

              <!-- Замена отеля -->
              <Transition name="fade">
                <div v-if="awaiting && order.offer" class="rounded-3xl bg-white p-4 border-2 border-ty shadow-[var(--shadow-soft)]">
                  <div class="flex items-center gap-2 text-sm font-semibold text-orange-600"><TriangleAlert :size="16" /> Гостиница отказала</div>
                  <div class="mt-1 text-[15px]">Нашли замену:</div>
                  <div class="mt-2 rounded-2xl bg-bg p-3">
                    <div class="flex items-center gap-0.5 text-ty-dark"><Star v-for="i in (order.offer.stars ?? 0)" :key="i" :size="12" fill="currentColor" /></div>
                    <div class="font-bold">{{ order.offer.name ?? order.offer.title }}</div>
                    <div class="text-xs text-muted flex items-center gap-1"><MapPin :size="11" />{{ order.offer.district ?? order.offer.subtitle }}</div>
                    <div class="mt-1.5 text-sm">
                      <span class="text-muted">Разница </span>
                      <b :class="(order.offer.price_diff ?? 0) > 0 ? 'text-ink' : 'text-emerald-600'">{{ (order.offer.price_diff ?? 0) > 0 ? '+' : '' }}{{ money(order.offer.price_diff ?? 0) }}</b>
                    </div>
                  </div>
                  <div v-if="order.decision_deadline_at" class="mt-2 text-xs text-muted flex items-center gap-1.5">
                    <Hourglass :size="12" /> Держим номер ещё <Countdown :to="order.decision_deadline_at" />
                  </div>
                  <div class="mt-3 grid grid-cols-2 gap-2">
                    <button class="btn btn-primary" :disabled="acting" @click="decide(true)">Берём</button>
                    <button class="btn btn-ghost" :disabled="acting" @click="decide(false)">Отменить поездку</button>
                  </div>
                </div>
              </Transition>

              <!-- Компоненты -->
              <div class="rounded-3xl bg-white p-2">
                <div v-for="s in clientSteps" :key="s.id" class="flex items-center gap-3 p-2.5 rounded-2xl">
                  <span class="grid place-items-center size-10 rounded-2xl bg-bg shrink-0"><StepIcon :type="s.type" :size="18" /></span>
                  <div class="min-w-0 flex-1">
                    <div class="text-sm font-semibold truncate">{{ s.title || s.label }}</div>
                    <div class="text-xs text-muted truncate">{{ clientText(s) }}</div>
                  </div>
                  <component :is="clientStepIcon[s.status]?.icon" :size="18" :stroke-width="2.6" :class="clientStepIcon[s.status]?.cls" />
                </div>
                <div v-if="!clientSteps.length" class="p-3 text-sm text-muted">Готовим состав поездки…</div>
              </div>

              <!-- Деньги -->
              <div class="rounded-3xl bg-white p-4 space-y-2.5 text-sm">
                <div class="flex items-center justify-between"><span class="flex items-center gap-2 text-muted"><Receipt :size="15" /> Стоимость поездки</span><b><Money :value="order.total_amount" /></b></div>
                <div class="flex items-center justify-between"><span class="flex items-center gap-2 text-muted"><Lock :size="15" /> Заблокировано</span><b><Money :value="order.hold_amount" /></b></div>
                <div class="flex items-center justify-between"><span class="flex items-center gap-2 text-muted"><Wallet :size="15" /> Списано</span><b :class="order.captured_amount ? 'text-emerald-600' : 'text-muted'">{{ order.captured_amount === null ? 'пока нет' : money(order.captured_amount) }}</b></div>
                <div v-if="order.penalty_amount > 0" class="flex items-center justify-between text-red-600"><span class="flex items-center gap-2"><TriangleAlert :size="15" /> Штраф поставщика</span><b><Money :value="order.penalty_amount" /></b></div>
              </div>

              <div v-if="order.failure_reason" class="rounded-2xl bg-red-50 text-red-700 text-xs p-3">{{ order.failure_reason }}</div>

              <button v-if="canCancel" class="btn btn-ghost w-full !bg-white text-red-600" :disabled="acting" @click="cancelOrder">Отменить заказ</button>
              <RouterLink v-else-if="['CONFIRMED','CANCELLED'].includes(order.status)" to="/console" class="btn btn-primary w-full">Новая поездка</RouterLink>
            </div>
          </div>
        </div>
      </section>

      <!-- ================= Под капотом ================= -->
      <section class="min-w-0">
        <div class="text-xs font-semibold uppercase tracking-wider text-muted mb-2 px-1">Под капотом</div>
        <div class="dark-panel p-4 sm:p-5 space-y-5">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div class="flex items-center gap-2 text-sm font-bold text-white"><Cpu :size="16" class="text-ty" /> Сага заказа
                <span v-if="order" class="font-normal text-zinc-500 text-xs">{{ order.strategy === 'HOLD_THEN_CONFIRM' ? 'резерв → выписка в конце' : 'сразу выписка' }} · замена: {{ order.replacement_policy }}</span>
              </div>
              <div class="mt-2"><WorkerIndicator dark detailed /></div>
            </div>
            <CrashButton dark />
          </div>

          <SagaGraph :steps="sortedSteps" />

          <div>
            <div class="flex items-center gap-2 text-sm font-bold text-white mb-2"><ScrollText :size="16" class="text-ty" /> Журнал событий <span class="text-xs text-zinc-500 font-normal">{{ events.length }}</span>
              <span class="ml-auto inline-flex items-center gap-1.5 rounded-full px-2 h-5 text-[10.5px] font-semibold"
                    :class="live.connected.value ? 'bg-emerald-500/15 text-emerald-300' : 'bg-white/5 text-zinc-500'"
                    :title="live.connected.value ? 'События приходят по WebSocket сразу после записи в БД' : 'Нет живого канала, обновляем опросом'">
                <span class="size-1.5 rounded-full" :class="live.connected.value ? 'bg-emerald-400 animate-pulse' : 'bg-zinc-500'" />
                {{ live.connected.value ? 'WebSocket · live' : 'опрос' }}
              </span>
            </div>
            <div class="rounded-2xl bg-black/40 border border-white/5 p-1.5">
              <EventLog :events="events" height="340px" />
            </div>
          </div>

          <div>
            <div class="flex items-center gap-2 text-sm font-bold text-white mb-2"><BookOpen :size="16" class="text-ty" /> Бухгалтерия поставщиков <span class="text-xs text-zinc-500 font-normal">что реально создано у поставщиков по этому заказу</span></div>
            <LedgerPanel :ledger="ledger" :names="supplierNames" />
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
