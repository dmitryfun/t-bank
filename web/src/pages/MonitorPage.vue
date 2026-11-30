<script setup lang="ts">
import { useAdmin } from '../stores/admin'
import AdminLock from '../components/AdminLock.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  Activity, Bot, Play, Square, ExternalLink, X, ShieldCheck, BadgeCheck, Hotel, Repeat, Undo2, CopyCheck,
  TimerReset, ServerCrash, Headset, Cpu, Server, CircleCheck, CircleX, Filter,
} from 'lucide-vue-next'
import { api, type Autopilot, type LiveSummary, type OrderEvent, type SupplierRequest } from '../api'
import { useLive, throttle } from '../utils/live'
import { usePoll } from '../utils/poll'
import { timeMs } from '../utils/format'
import { useWorkers } from '../stores/workers'
import StepIcon from '../components/StepIcon.vue'

const MAX = 400
const events = ref<OrderEvent[]>([])
const supplierReqs = ref<SupplierRequest[]>([])
const summary = ref<LiveSummary | null>(null)
const admin = useAdmin()
const autopilot = ref<Autopilot | null>(null)
const focus = ref<string | null>(null)
const busy = ref(false)
const flash = ref<Record<string, number>>({})

// ---------------------------------------------------------------- данные

function pushEvent(e: OrderEvent) {
  if (events.value.length && events.value[events.value.length - 1].id >= e.id) {
    if (events.value.some((x) => x.id === e.id)) return
  }
  const next = [...events.value, e].sort((a, b) => a.id - b.id)
  events.value = next.length > MAX ? next.slice(next.length - MAX) : next
}
function pushSupplier(r: SupplierRequest) {
  if (supplierReqs.value.some((x) => x.id === r.id)) return
  const next = [...supplierReqs.value, r].sort((a, b) => a.id - b.id)
  supplierReqs.value = next.length > MAX ? next.slice(next.length - MAX) : next
}

async function loadSummary() {
  try {
    const s = await api.liveSummary()
    const prev = summary.value
    if (prev) {
      for (const r of s.requirements) {
        const old = prev.requirements.find((x) => x.key === r.key)?.orders ?? 0
        if (r.orders > old) flash.value = { ...flash.value, [r.key]: Date.now() }
      }
    }
    summary.value = s
    autopilot.value = s.autopilot
  } catch { /* сервер недоступен: индикатор LIVE погаснет */ }
}
const refreshSummary = throttle(() => { loadSummary() }, 800)

async function backfill() {
  try {
    const [ev, sup] = await Promise.all([api.events(0, 200), api.supplierLog(150)])
    ev.forEach(pushEvent)
    sup.forEach(pushSupplier)
  } catch { /* повторим при переподключении */ }
  loadSummary()
}

const live = useLive({
  onOpen: backfill,
  onEvent: (e) => {
    pushEvent(e)
    stamps.push(Date.now())
    if (/^(AUDIT_|ORDER_|REQUIRES_ATTENTION|AUTOPILOT_|WORKER_)/.test(e.type)) refreshSummary()
  },
  onSupplier: (r) => { pushSupplier(r); stamps.push(Date.now()) },
})
usePoll(loadSummary, 4000)

// поток событий в минуту (для индикатора LIVE)
const stamps: number[] = []
const perMinute = ref(0)
const rateTimer = window.setInterval(() => {
  const cut = Date.now() - 60_000
  while (stamps.length && stamps[0] < cut) stamps.shift()
  perMinute.value = stamps.length
}, 1000)
onBeforeUnmount(() => clearInterval(rateTimer))

const workersStore = useWorkers()
let unsubWorkers: () => void = () => {}
onMounted(() => (unsubWorkers = workersStore.subscribe()))
onBeforeUnmount(() => unsubWorkers())

// ---------------------------------------------------------------- автопилот

async function toggleAutopilot() {
  if (!autopilot.value) return
  busy.value = true
  try {
    autopilot.value = await api.setAutopilot({ running: !autopilot.value.running, interval_s: autopilot.value.interval_s || 6, only: autopilot.value.only })
    loadSummary()
  } catch { /* ошибка покажется в состоянии */ } finally { busy.value = false }
}
async function setInterval_(v: number) {
  if (!autopilot.value) return
  autopilot.value = await api.setAutopilot({ running: autopilot.value.running, interval_s: v, only: autopilot.value.only })
}

// ---------------------------------------------------------------- фильтр по заказу

const shownEvents = computed(() => focus.value ? events.value.filter((e) => e.order_id === focus.value) : events.value)
const shownSupplier = computed(() => focus.value ? supplierReqs.value.filter((r) => r.order_ref === focus.value) : supplierReqs.value)
const shownAudits = computed(() => {
  const list = summary.value?.recent_audits ?? []
  return focus.value ? list.filter((a) => a.order_id === focus.value) : list
})
function toggleFocus(id: string | null | undefined) {
  if (!id) return
  focus.value = focus.value === id ? null : id
}

// ---------------------------------------------------------------- автопрокрутка лент

const evBox = ref<HTMLElement | null>(null)
const supBox = ref<HTMLElement | null>(null)
const stick = { ev: true, sup: true }
function onScroll(which: 'ev' | 'sup') {
  const el = which === 'ev' ? evBox.value : supBox.value
  if (el) stick[which] = el.scrollHeight - el.scrollTop - el.clientHeight < 60
}
watch(() => shownEvents.value.length, async () => {
  if (!stick.ev) return
  await nextTick()
  evBox.value?.scrollTo({ top: evBox.value.scrollHeight })
})
watch(() => shownSupplier.value.length, async () => {
  if (!stick.sup) return
  await nextTick()
  supBox.value?.scrollTo({ top: supBox.value.scrollHeight })
})
watch(focus, async () => {
  stick.ev = stick.sup = true
  await nextTick()
  evBox.value?.scrollTo({ top: evBox.value.scrollHeight })
  supBox.value?.scrollTo({ top: supBox.value.scrollHeight })
})

// ---------------------------------------------------------------- оформление

function hue(id: string | null | undefined) {
  if (!id) return 0
  let h = 0
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) % 360
  return h
}
function chipStyle(id: string | null | undefined) {
  const h = hue(id)
  return { background: `hsl(${h} 70% 50% / .16)`, color: `hsl(${h} 85% 74%)`, borderColor: `hsl(${h} 70% 60% / .35)` }
}
const short = (id: string | null | undefined) => (id ? id.slice(0, 6) : '')

function actorLabel(a: string) {
  if (a === 'api') return 'API'
  if (a === 'auditor') return 'аудитор'
  if (a.startsWith('w-')) return 'воркер ' + a.slice(-4)
  return a
}
const levelText: Record<string, string> = {
  info: 'text-zinc-300', success: 'text-emerald-300', warning: 'text-amber-300', error: 'text-red-300',
}
function rowClass(e: OrderEvent) {
  if (e.type === 'AUTOPILOT_SCENARIO') return 'bg-ty/[.07] border-l-2 border-ty'
  if (e.type === 'AUDIT_PASSED') return 'bg-emerald-500/[.07] border-l-2 border-emerald-400'
  if (e.type === 'AUDIT_FAILED') return 'bg-red-500/15 border-l-2 border-red-500'
  if (e.type === 'WORKER_CRASHED') return 'bg-red-500/10 border-l-2 border-red-500'
  if (e.type === 'STATUS_RESOLVED' || e.type === 'WORKER_TAKEOVER' || e.type === 'RECOVERY' || e.type === 'IDEMPOTENT_REPLAY')
    return 'bg-sky-500/[.07] border-l-2 border-sky-400'
  return 'border-l-2 border-transparent'
}

const SUP: Record<string, string> = { airline: 'Авиакомпания', hotel: 'Гостиница', transfer: 'Трансфер', insurance: 'Страховая', bank: 'Банк' }
const SUP_TYPE: Record<string, string> = { airline: 'FLIGHT', hotel: 'HOTEL', transfer: 'TRANSFER', insurance: 'INSURANCE', bank: 'PAYMENT' }
const OP: Record<string, string> = {
  book: 'бронирование', cancel: 'отмена', status: 'запрос статуса', alternatives: 'поиск замены', issue: 'выписка билета', capture: 'списание',
}
const MODE: Record<string, string> = {
  REJECT: 'отказ', ERROR_5XX: 'сбой 503', TIMEOUT_BUT_BOOKED: 'таймаут, но бронь создана', TIMEOUT_NOT_BOOKED: 'таймаут, брони нет',
  LATE_CONFIRM: 'ответит с опозданием', NO_ALTERNATIVES: 'замен нет',
}
function httpCls(c: number) {
  if (c >= 500) return 'bg-red-500/20 text-red-300'
  if (c >= 400 && c !== 404) return 'bg-amber-500/20 text-amber-300'
  if (c === 404) return 'bg-zinc-500/20 text-zinc-300'
  return 'bg-emerald-500/15 text-emerald-300'
}

const REQ_ICON: Record<string, unknown> = {
  status: BadgeCheck, hotel_fail: Hotel, replaced: Repeat, compensated: Undo2, no_dup: CopyCheck,
  ambiguous: TimerReset, recovered: ServerCrash, operator: Headset,
}
const FROM_CASE = new Set(['status', 'hotel_fail', 'no_dup'])
const reqs = computed(() => {
  const list = summary.value?.requirements ?? []
  return [...list].sort((a, b) => Number(FROM_CASE.has(b.key)) - Number(FROM_CASE.has(a.key)))
})
const now = ref(Date.now())
const nowTimer = window.setInterval(() => (now.value = Date.now()), 500)
onBeforeUnmount(() => clearInterval(nowTimer))
const isFlash = (k: string) => now.value - (flash.value[k] ?? 0) < 1600

const STATUS_RU: Record<string, string> = {
  CONFIRMED: 'подтверждён', CANCELLED: 'отменён с откатом', REQUIRES_ATTENTION: 'у оператора',
}
const kpi = computed(() => {
  const s = summary.value
  const by = s?.orders.by_status ?? {}
  const inWork = (by.PROCESSING ?? 0) + (by.AWAITING_CUSTOMER ?? 0) + (by.COMPENSATING ?? 0)
  return [
    { label: 'Заказов', value: s?.orders.total ?? 0, sub: `в работе сейчас: ${inWork}`, tone: 'text-white' },
    { label: 'Подтверждено', value: by.CONFIRMED ?? 0, sub: 'единый статус «Поездка подтверждена»', tone: 'text-emerald-300' },
    { label: 'Отменено с откатом', value: by.CANCELLED ?? 0, sub: 'всё подтверждённое отменено, деньги разблокированы', tone: 'text-violet-300' },
    { label: 'У оператора', value: by.REQUIRES_ATTENTION ?? 0, sub: 'отмена не прошла автоматически', tone: (by.REQUIRES_ATTENTION ?? 0) ? 'text-amber-300' : 'text-zinc-300' },
    { label: 'Проверено аудитором', value: `${s?.audit.passed ?? 0}/${s?.audit.checked ?? 0}`, sub: s?.audit.failed ? `нарушений: ${s.audit.failed}` : 'нарушений: 0', tone: s?.audit.failed ? 'text-red-300' : 'text-emerald-300' },
    { label: 'Двойных броней', value: s?.audit.duplicates ?? 0, sub: `запросов к поставщикам: ${s?.supplier_requests ?? 0}`, tone: s?.audit.duplicates ? 'text-red-300' : 'text-emerald-300' },
  ]
})
const intervals = [3, 5, 8, 15]
/** Живые воркеры и упавшие за последние 20 с (зачёркнуты): видно, как упавшего сменяет новый. */
const shownWorkers = computed(() => workersStore.workers.filter(
  (w) => w.alive || now.value - new Date(w.last_seen).getTime() < 20_000,
))
</script>

<template>
  <div class="monitor h-screen flex flex-col bg-[#0B0C0E] text-zinc-100 overflow-hidden">
    <!-- ======================= шапка ======================= -->
    <header class="shrink-0 flex items-center gap-4 px-5 h-16 border-b border-white/[.06]">
      <div class="flex items-center gap-3 min-w-0">
        <div class="size-9 rounded-xl bg-ty text-ink grid place-items-center font-black text-lg">Т</div>
        <div class="min-w-0">
          <div class="font-bold leading-tight truncate">Монитор оркестратора</div>
          <div class="text-[11.5px] text-zinc-500 leading-tight truncate">Т-Путешествия · составное бронирование · Saga</div>
        </div>
      </div>

      <div class="flex items-center gap-2 rounded-full h-8 px-3 text-xs font-semibold border"
           :class="live.connected.value ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : 'border-red-500/30 bg-red-500/10 text-red-300'">
        <span class="relative flex size-2">
          <span v-if="live.connected.value" class="absolute inline-flex size-full rounded-full bg-emerald-400 opacity-70 animate-ping" />
          <span class="relative inline-flex size-2 rounded-full" :class="live.connected.value ? 'bg-emerald-400' : 'bg-red-500'" />
        </span>
        {{ live.connected.value ? 'LIVE · WebSocket' : 'нет связи, переподключаемся…' }}
        <span v-if="live.connected.value" class="text-emerald-300/60 tnum">· {{ perMinute }} соб/мин</span>
      </div>

      <div class="hidden xl:flex items-center gap-1.5">
        <span v-for="w in shownWorkers" :key="w.worker_id"
              class="inline-flex items-center gap-1.5 rounded-lg px-2 h-7 text-[11px] font-mono border"
              :class="w.alive ? 'border-emerald-500/20 bg-emerald-500/[.06] text-emerald-300' : 'border-white/5 text-zinc-600 line-through'"
              :title="`шагов выполнено: ${w.steps_done}`">
          <Cpu :size="12" /> {{ w.worker_id.slice(-4) }}
        </span>
        <span class="inline-flex items-center gap-1.5 rounded-lg px-2 h-7 text-[11px] font-mono border border-sky-500/20 bg-sky-500/[.06] text-sky-300" title="Аудитор — отдельный процесс">
          <ShieldCheck :size="12" /> аудитор
        </span>
      </div>

      <div class="ml-auto flex items-center gap-2">
        <template v-if="!admin.admin">
          <span class="inline-flex items-center gap-1.5 h-9 px-3 rounded-xl text-sm border border-white/10" :class="autopilot?.running ? 'text-ty' : 'text-zinc-400'">
            <Bot :size="16" /> Автопилот {{ autopilot?.running ? 'работает' : 'выключен' }}
          </span>
          <AdminLock dark text="Войти" />
        </template>
        <div v-else class="flex items-center rounded-xl border border-white/10 overflow-hidden h-9">
          <button class="flex items-center gap-2 px-3 h-full text-sm font-semibold transition cursor-pointer disabled:opacity-50"
                  :class="autopilot?.running ? 'bg-ty text-ink' : 'bg-white/5 hover:bg-white/10 text-zinc-100'"
                  :disabled="busy || !autopilot" @click="toggleAutopilot">
            <Bot :size="16" />
            Автопилот
            <component :is="autopilot?.running ? Square : Play" :size="13" />
          </button>
          <select class="bg-transparent text-xs text-zinc-300 px-2 h-full outline-none border-l border-white/10 cursor-pointer"
                  :value="autopilot?.interval_s ?? 6" @change="setInterval_(Number(($event.target as HTMLSelectElement).value))"
                  title="Как часто создавать заказ">
            <option v-for="i in intervals" :key="i" :value="i" class="text-ink">каждые {{ i }} с</option>
          </select>
        </div>
        <RouterLink to="/" target="_blank" class="flex items-center gap-1.5 h-9 px-3 rounded-xl bg-white/5 hover:bg-white/10 text-sm">
          Приложение <ExternalLink :size="14" />
        </RouterLink>
      </div>
    </header>

    <!-- ======================= цифры ======================= -->
    <section class="shrink-0 grid grid-cols-3 lg:grid-cols-6 gap-3 px-5 pt-4">
      <div v-for="k in kpi" :key="k.label" class="rounded-2xl bg-white/[.03] border border-white/[.06] px-4 py-3 min-w-0">
        <div class="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold truncate">{{ k.label }}</div>
        <div class="text-3xl font-bold tnum mt-0.5" :class="k.tone">{{ k.value }}</div>
        <div class="text-[11px] text-zinc-500 truncate" :title="k.sub">{{ k.sub }}</div>
      </div>
    </section>

    <div v-if="focus" class="shrink-0 mx-5 mt-3 flex items-center gap-2 rounded-xl px-3 h-9 text-sm border" :style="chipStyle(focus)">
      <Filter :size="14" /> Показан один заказ <span class="font-mono">#{{ short(focus) }}</span>
      <RouterLink :to="`/orders/${focus}`" target="_blank" class="underline underline-offset-2 ml-2">открыть заказ</RouterLink>
      <button class="ml-auto flex items-center gap-1 cursor-pointer opacity-80 hover:opacity-100" @click="focus = null"><X :size="14" /> показать всё</button>
    </div>

    <!-- ======================= три колонки ======================= -->
    <main class="flex-1 min-h-0 grid grid-cols-12 gap-3 p-5 pt-3">
      <!-- оркестратор -->
      <section class="col-span-12 lg:col-span-5 min-h-0 flex flex-col rounded-2xl bg-white/[.02] border border-white/[.06]">
        <div class="shrink-0 flex items-center gap-2 px-4 h-11 border-b border-white/[.06]">
          <Activity :size="16" class="text-ty" />
          <span class="font-semibold text-sm">Оркестратор</span>
          <span class="text-xs text-zinc-500 truncate">решения саги: шаги, таймауты, компенсации</span>
        </div>
        <div ref="evBox" class="flex-1 min-h-0 overflow-y-auto px-2 py-2 font-mono text-[12px] leading-[1.45]" @scroll="onScroll('ev')">
          <div v-for="e in shownEvents" :key="e.id" class="row flex gap-2 items-start rounded-md px-2 py-[3px]" :class="rowClass(e)">
            <span class="text-zinc-600 shrink-0 tnum">{{ timeMs(e.created_at).slice(0, 8) }}</span>
            <button v-if="e.order_id" class="shrink-0 rounded border px-1 text-[10.5px] font-semibold cursor-pointer" :style="chipStyle(e.order_id)" @click="toggleFocus(e.order_id)">{{ short(e.order_id) }}</button>
            <span v-else class="shrink-0 rounded border border-white/10 px-1 text-[10.5px] text-zinc-500">система</span>
            <span v-if="e.step_type" class="shrink-0 text-zinc-400 mt-[2px]"><StepIcon :type="e.step_type" :size="13" /></span>
            <span class="min-w-0 flex-1 break-words" :class="levelText[e.level] ?? 'text-zinc-300'">{{ e.message }}</span>
            <span class="shrink-0 text-[10.5px] text-zinc-600 hidden 2xl:inline">{{ actorLabel(e.actor) }}</span>
          </div>
          <div v-if="!shownEvents.length" class="text-zinc-600 p-4 font-sans text-sm">Событий пока нет. Включите автопилот или оформите поездку в приложении.</div>
        </div>
      </section>

      <!-- поставщики -->
      <section class="col-span-12 lg:col-span-3 min-h-0 flex flex-col rounded-2xl bg-white/[.02] border border-white/[.06]">
        <div class="shrink-0 flex items-center gap-2 px-4 h-11 border-b border-white/[.06]">
          <Server :size="16" class="text-ty" />
          <span class="font-semibold text-sm">Поставщики</span>
          <span class="text-xs text-zinc-500 truncate">что реально произошло у них</span>
        </div>
        <div ref="supBox" class="flex-1 min-h-0 overflow-y-auto px-2 py-2 text-[12px] leading-[1.4]" @scroll="onScroll('sup')">
          <div v-for="r in shownSupplier" :key="r.id" class="row rounded-md px-2 py-1.5 border-l-2"
               :class="r.http_status >= 500 ? 'border-red-500/70 bg-red-500/[.05]' : (r.mode !== 'OK' && r.mode !== 'SLOW') ? 'border-amber-400/70 bg-amber-500/[.04]' : 'border-transparent'">
            <div class="flex items-center gap-1.5">
              <span class="text-zinc-400"><StepIcon :type="SUP_TYPE[r.supplier] ?? ''" :size="13" /></span>
              <span class="font-semibold text-zinc-200">{{ SUP[r.supplier] ?? r.supplier }}</span>
              <span class="text-zinc-500">{{ OP[r.op] ?? r.op }}</span>
              <span class="ml-auto shrink-0 rounded px-1.5 font-mono text-[10.5px] font-bold" :class="httpCls(r.http_status)">{{ r.http_status }}</span>
            </div>
            <div class="flex items-start gap-1.5 mt-0.5">
              <button v-if="r.order_ref" class="shrink-0 rounded border px-1 text-[10px] font-mono font-semibold cursor-pointer" :style="chipStyle(r.order_ref)" @click="toggleFocus(r.order_ref)">{{ short(r.order_ref) }}</button>
              <span class="text-zinc-400 min-w-0 break-words">
                <span v-if="MODE[r.mode]" class="text-amber-300 font-medium">{{ MODE[r.mode] }} · </span>{{ r.note }}
                <span v-if="r.booking_id" class="font-mono text-zinc-500"> {{ r.booking_id }}</span>
              </span>
            </div>
          </div>
          <div v-if="!shownSupplier.length" class="text-zinc-600 p-4 text-sm">Запросов к поставщикам пока нет.</div>
        </div>
      </section>

      <!-- аудитор -->
      <section class="col-span-12 lg:col-span-4 min-h-0 flex flex-col rounded-2xl bg-white/[.02] border border-white/[.06]">
        <div class="shrink-0 flex items-center gap-2 px-4 h-11 border-b border-white/[.06]">
          <ShieldCheck :size="16" class="text-ty" />
          <span class="font-semibold text-sm">Аудитор</span>
          <span class="text-xs text-zinc-500 truncate">независимая проверка каждого заказа</span>
        </div>

        <div class="shrink-0 px-3 pt-3">
          <div class="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold px-1 mb-1.5">Требования кейса → сколько заказов это доказали</div>
          <div class="grid grid-cols-2 gap-1.5">
            <div v-for="r in reqs" :key="r.key"
                 class="flex items-center gap-2 rounded-xl px-2.5 h-10 border transition-all duration-500"
                 :class="[isFlash(r.key) ? 'border-ty bg-ty/15 scale-[1.02]' : r.orders ? 'border-emerald-500/20 bg-emerald-500/[.05]' : 'border-white/[.06] bg-white/[.02]']">
              <component :is="REQ_ICON[r.key]" :size="15" :class="r.orders ? 'text-emerald-300' : 'text-zinc-600'" />
              <span class="text-[12px] leading-tight min-w-0 flex-1" :class="r.orders ? 'text-zinc-200' : 'text-zinc-500'">
                {{ r.title }}<span v-if="FROM_CASE.has(r.key)" class="text-ty/80"> *</span>
              </span>
              <span class="tnum font-bold text-sm" :class="r.orders ? 'text-emerald-300' : 'text-zinc-600'">{{ r.orders }}</span>
            </div>
          </div>
          <div class="text-[10.5px] text-zinc-600 px-1 mt-1.5">* прямо названо в условии кейса как то, что нужно показать</div>
        </div>

        <div class="flex-1 min-h-0 overflow-y-auto px-3 py-3 space-y-2">
          <TransitionGroup name="list">
            <div v-for="a in shownAudits" :key="a.order_id + a.audited_at" class="rounded-xl border px-3 py-2.5"
                 :class="a.ok ? 'border-white/[.07] bg-white/[.02]' : 'border-red-500/40 bg-red-500/10'">
              <div class="flex items-center gap-2 text-[12.5px]">
                <component :is="a.ok ? CircleCheck : CircleX" :size="16" :class="a.ok ? 'text-emerald-400' : 'text-red-400'" />
                <button class="rounded border px-1 text-[10.5px] font-mono font-semibold cursor-pointer" :style="chipStyle(a.order_id)" @click="toggleFocus(a.order_id)">{{ short(a.order_id) }}</button>
                <span class="text-zinc-300 truncate">{{ a.route }}</span>
                <span class="ml-auto shrink-0 text-[11px]" :class="a.status === 'CONFIRMED' ? 'text-emerald-300' : a.status === 'CANCELLED' ? 'text-violet-300' : 'text-amber-300'">{{ STATUS_RU[a.status] ?? a.status }}</span>
              </div>
              <ul class="mt-1.5 space-y-0.5">
                <li v-for="c in a.checks" :key="c.id" class="flex gap-1.5 text-[11.5px] leading-snug">
                  <span :class="c.ok ? 'text-emerald-400' : 'text-red-400'">{{ c.ok ? '✓' : '✕' }}</span>
                  <span><span class="text-zinc-200">{{ c.title }}</span> <span class="text-zinc-500">— {{ c.detail }}</span></span>
                </li>
              </ul>
            </div>
          </TransitionGroup>
          <div v-if="!shownAudits.length" class="text-zinc-600 text-sm p-2">Аудитор проверяет заказы через несколько секунд после завершения.</div>
        </div>
      </section>
    </main>

    <footer class="shrink-0 px-5 pb-3 -mt-1 text-[11px] text-zinc-600 flex items-center gap-4">
      <span>Слева — что решил оркестратор, в центре — что реально получили поставщики, справа — независимая сверка одного с другим.</span>
      <span class="ml-auto">Нажмите на цветной номер заказа, чтобы проследить его через все три колонки.</span>
    </footer>
  </div>
</template>

<style scoped>
.row { animation: fade-up .3s ease-out both; }
</style>
