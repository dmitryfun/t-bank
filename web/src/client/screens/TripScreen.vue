<script setup lang="ts">
// F3–F7, X1 · Оформление заказа вживую. Экран один, вид зависит от статуса заказа в оркестраторе:
// PROCESSING → «Оформляем», AWAITING_CUSTOMER → шторка замены отеля, COMPENSATING → «Отменяем»,
// CONFIRMED → «Поездка оформлена», CANCELLED → «Отменили», REQUIRES_ATTENTION → «Проверяем вручную».
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Check, X, Undo2, Minus, Clock, RotateCcw, Hourglass, Lock, LoaderCircle, Plane, Hotel, Car, ShieldCheck, Ticket, Wallet,
} from 'lucide-vue-next'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import Sheet from '../ui/Sheet.vue'
import StepDot from '../ui/StepDot.vue'
import JuryPanel from '../ui/JuryPanel.vue'
import TbIcon from '../ui/TbIcon.vue'
import { useCountUp } from '../ui/countUp'
import { api, type Order, type OrderEvent, type Step } from '../../api'
import { money, parseDate, timeShort } from '../../utils/format'
import { throttle, useLive } from '../../utils/live'
import { useToasts } from '../../stores/toast'

const props = defineProps<{ id: string }>()
const router = useRouter()
const toasts = useToasts()
const order = ref<Order | null>(null)
const notFound = ref(false)
const busy = ref(false)

async function load() {
  try {
    order.value = await api.order(props.id)
  } catch (e) {
    if ((e as { status?: number }).status === 404) notFound.value = true
  }
}
const refresh = throttle(load, 200)
const events = ref<OrderEvent[]>([])
async function loadEvents() {
  try { events.value = await api.orderEvents(props.id) } catch { /* журнал подтянется при следующем событии */ }
}
function onEvent(e: OrderEvent) {
  if (!events.value.some((x) => x.id === e.id)) events.value = [...events.value, e]
  refresh()
}
useLive({ order: () => props.id, onEvent, onOpen: () => { load(); loadEvents() } })
const safety = window.setInterval(() => { load(); loadEvents() }, 4000)
onMounted(() => { load(); loadEvents() })
onBeforeUnmount(() => window.clearInterval(safety))

const status = computed(() => order.value?.status)
const latest = computed<Step[]>(() => {
  const m = new Map<string, Step>()
  for (const s of order.value?.steps ?? []) {
    const cur = m.get(s.type)
    if (!cur || s.revision > cur.revision) m.set(s.type, s)
  }
  return [...m.values()].sort((a, b) => a.seq - b.seq).filter((s) => s.type !== 'CAPTURE')
})
const bookings = computed(() => latest.value.filter((s) => ['FLIGHT', 'HOTEL', 'TRANSFER', 'INSURANCE'].includes(s.type)))
const failedHotel = computed(() => [...(order.value?.steps ?? [])].filter((s) => s.type === 'HOTEL' && s.status === 'FAILED').sort((a, b) => b.revision - a.revision)[0])

const done = (s: Step) => ['CONFIRMED', 'COMPENSATED', 'SKIPPED', 'FAILED'].includes(s.status)
const progress = computed(() => {
  const all = latest.value.length || 1
  return { n: latest.value.filter(done).length, all }
})
const segs = computed(() => Array.from({ length: progress.value.all }, (_, i) => i < progress.value.n))

type Look = { icon: typeof Check; ring: string; fg: string; spin?: boolean }
function look(s: Step): Look {
  switch (s.status) {
    case 'CONFIRMED': return { icon: Check, ring: 'bg-[#FFDD2D]', fg: 'text-[#333]' }
    case 'FAILED': return { icon: X, ring: 'bg-[#F52222]', fg: 'text-white' }
    case 'COMPENSATED': return { icon: Undo2, ring: 'bg-[#E1E3E4]', fg: 'text-[#333]' }
    case 'COMPENSATION_FAILED': return { icon: Clock, ring: 'bg-white border-2 border-[#FAA805]', fg: 'text-[#FAA805]' }
    case 'SKIPPED': return { icon: Minus, ring: 'bg-white border-2 border-[#C6CAD0]', fg: 'text-[#9299A2]' }
    case 'WAITING': return { icon: Minus, ring: 'bg-[#E1E3E4]', fg: 'text-transparent' }
    case 'UNKNOWN': return { icon: Clock, ring: 'bg-white border-2 border-[#FAA805]', fg: 'text-[#FAA805]' }
    default: return { icon: LoaderCircle, ring: 'bg-white', fg: 'text-[#FFC400]', spin: true }
  }
}
function stepTitle(s: Step): string {
  if (s.type === 'PAYMENT') return `Блокировка ${money(order.value?.hold_amount)}`
  if (s.type === 'HOTEL' && s.title) return `Гостиница · ${s.title.replace(/\s*★+$/, '')}`
  return s.label
}
function stepNote(s: Step): { text: string; tone: 'muted' | 'warn' | 'bad' } {
  const st = s.status
  if (s.type === 'PAYMENT') {
    if (st === 'CONFIRMED' && order.value?.status === 'REQUIRES_ATTENTION') return { text: 'Снимем сразу после отмены билета', tone: 'muted' }
    if (st === 'CONFIRMED') return { text: `Карта •• 7572 · ${timeShort(s.updated_at)}`, tone: 'muted' }
    if (st === 'COMPENSATING') return { text: 'Снимаем блокировку…', tone: 'muted' }
    if (st === 'COMPENSATED') return { text: 'Блокировка снята', tone: 'muted' }
    return { text: 'Блокируем на карте •• 7572…', tone: 'muted' }
  }
  if (st === 'UNKNOWN') return { text: 'Ответ задержался — уточняем у партнёра, повторно не бронируем', tone: 'warn' }
  if (st === 'FAILED' && s.type === 'HOTEL') return { text: 'Отель не подтвердил бронь', tone: 'bad' }
  if (st === 'FAILED') return { text: s.critical ? 'Партнёр отказал' : 'Не удалось, деньги не списаны', tone: 'bad' }
  if (st === 'COMPENSATION_FAILED') return { text: 'Партнёр не подтвердил отмену — завершит специалист', tone: 'warn' }
  if (st === 'COMPENSATED') return { text: s.penalty ? `Отменено · штраф ${money(s.penalty)}` : 'Резерв снят · штраф 0 ₽', tone: 'muted' }
  if (st === 'SKIPPED') return { text: s.type === 'TICKET_ISSUE' ? 'Билет не выписывали' : 'Не понадобилось', tone: 'muted' }
  if (st === 'CONFIRMED') {
    if (s.type === 'FLIGHT' && order.value?.strategy === 'HOLD_THEN_CONFIRM') return { text: `Место в резерве · ${s.supplier_ref ?? ''}`, tone: 'muted' }
    return { text: s.supplier_ref ? `Подтверждено · ${s.supplier_ref}` : 'Подтверждено', tone: 'muted' }
  }
  if (s.type === 'TICKET_ISSUE') return { text: 'Последним шагом — точка невозврата', tone: 'muted' }
  if (st === 'WAITING') return { text: '', tone: 'muted' }
  if (st === 'COMPENSATING') return { text: 'Отменяем…', tone: 'muted' }
  return { text: 'Бронируем…', tone: 'muted' }
}
const noteCls = { muted: 'text-[#9299A2]', warn: 'text-[#EF8007]', bad: 'text-[#F52222]' }
const typeIcon: Record<string, typeof Plane> = { FLIGHT: Plane, HOTEL: Hotel, TRANSFER: Car, INSURANCE: ShieldCheck, TICKET_ISSUE: Ticket, PAYMENT: Wallet }

// --- шторка замены отеля
const sheet = ref(false)
watch(status, (s) => (sheet.value = s === 'AWAITING_CUSTOMER'), { immediate: true })
const now = ref(Date.now())
const tick = window.setInterval(() => (now.value = Date.now()), 1000)
onBeforeUnmount(() => window.clearInterval(tick))
const left = computed(() => {
  const dl = parseDate(order.value?.decision_deadline_at)?.getTime()
  if (!dl) return null
  const s = Math.max(0, Math.round((dl - now.value) / 1000))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
})
async function decide(accept: boolean) {
  busy.value = true
  try { await api.decision(props.id, accept); await load() } catch (e) { toasts.error('Не получилось', e) } finally { busy.value = false }
}
async function cancel() {
  busy.value = true
  try { await api.cancel(props.id); await load() } catch (e) { toasts.error('Отменить нельзя', e) } finally { busy.value = false }
}

const penalty = computed(() => order.value?.penalty_amount ?? 0)
const paymentReleased = computed(() => latest.value.some((s) => s.type === 'PAYMENT' && s.status === 'COMPENSATED'))
const finalTitle = computed(() => {
  switch (status.value) {
    case 'CONFIRMED': return 'Поездка оформлена'
    case 'CANCELLED': return penalty.value ? `Поездку отменили, штраф ${money(penalty.value)}` : 'Поездку отменили без штрафа'
    case 'REQUIRES_ATTENTION': return 'Проверяем отмену вручную'
    default: return ''
  }
})
function rowCls(s: Step) {
  if (s.status === 'UNKNOWN') return 'warn-breathe'
  if (['PENDING', 'IN_PROGRESS', 'COMPENSATING'].includes(s.status)) return 'breathe'
  return ''
}
const shownCaptured = useCountUp(computed(() => order.value?.captured_amount ?? 0), 1100)
const COLORS = ['#FFDD2D', '#428BF9', '#00B92D', '#FF7C13', '#F52222', '#8C5CF5']
const confetti = Array.from({ length: 22 }, (_, i) => {
  const a = (i / 22) * Math.PI * 2 + Math.random() * 0.3, r = 70 + Math.random() * 60
  return {
    i,
    style: {
      width: `${5 + Math.random() * 4}px`, height: `${8 + Math.random() * 6}px`, background: COLORS[i % COLORS.length],
      '--dx': `${Math.cos(a) * r}px`, '--dy': `${Math.sin(a) * r + 30}px`, '--rot': `${Math.random() * 540 - 270}deg`,
      animationDelay: `${0.15 + Math.random() * 0.15}s`, marginLeft: '-4px', marginTop: '-6px',
    } as Record<string, string>,
  }
})
const working = computed(() => status.value === 'PROCESSING' || status.value === 'AWAITING_CUSTOMER' || status.value === 'COMPENSATING')
</script>

<template>
  <Screen>
    <template #nav><NavBar :title="working ? 'Оформление' : undefined" back="/trips" /></template>

    <div v-if="notFound" class="px-4 pt-10 text-center text-[#9299A2]">Заказ не найден</div>
    <div v-else-if="!order" class="px-4 pt-2 space-y-3">
      <div class="h-8 w-60 rounded-xl bg-[rgba(0,16,36,.03)]" /><div class="h-72 rounded-3xl bg-[rgba(0,16,36,.03)]" />
    </div>

    <!-- В процессе: оформление или откат -->
    <div v-else-if="working" class="px-4 pt-1 pb-6">
      <h1 class="text-[28px] font-bold text-[#333] leading-8">{{ status === 'COMPENSATING' ? 'Отменяем поездку' : 'Оформляем поездку' }}</h1>
      <div class="mt-3 flex gap-1.5">
        <span v-for="(on, i) in segs" :key="i" class="h-1 flex-1 rounded-full bg-[#E1E3E4] overflow-hidden">
          <span class="block h-full bg-[#FFDD2D] rounded-full transition-[width] duration-700 ease-out" :style="{ width: on ? '100%' : '0%' }" />
        </span>
      </div>
      <div class="mt-2 text-[13px] text-[#9299A2]">
        <template v-if="status === 'COMPENSATING'">{{ order.failure_reason || 'Отменяем в обратном порядке' }}</template>
        <template v-else>Шаг {{ Math.min(progress.n + 1, progress.all) }} из {{ progress.all }} · можно закрыть приложение</template>
      </div>

      <TransitionGroup tag="div" name="row" class="mt-4 rounded-3xl bg-white p-4 shadow-[var(--tb-shadow-panel)] space-y-2">
        <div v-for="s in latest" :key="s.id" class="flex gap-3 -mx-2 px-2 py-1 rounded-xl transition-colors" :class="rowCls(s)">
          <StepDot :status="s.status" class="mt-0.5" />
          <div class="min-w-0">
            <div class="text-[16px] leading-5" :class="s.status === 'WAITING' ? 'text-[#9299A2]' : 'text-[#333] font-medium'">{{ stepTitle(s) }}</div>
            <div v-if="stepNote(s).text" class="text-[13px] leading-4 mt-0.5" :class="noteCls[stepNote(s).tone]">{{ stepNote(s).text }}</div>
          </div>
        </div>
      </TransitionGroup>
    </div>

    <!-- Финал -->
    <div v-else class="px-4 pt-10 pb-6 text-center">
      <div class="relative mx-auto size-20">
        <template v-if="status === 'CONFIRMED'">
          <span class="ring absolute inset-0 rounded-full border-2 border-[#FFDD2D]" />
          <span class="ring r2 absolute inset-0 rounded-full border-2 border-[#FFDD2D]" />
          <span v-for="c in confetti" :key="c.i" class="confetti absolute left-1/2 top-1/2 rounded-[2px]" :style="c.style" />
        </template>
        <div
          class="relative size-20 rounded-full grid place-items-center pop"
          :class="status === 'CONFIRMED' ? 'bg-[#FFDD2D]' : status === 'CANCELLED' ? 'bg-[rgba(0,16,36,.06)]' : 'bg-[#FFF2B8]'"
        >
          <svg v-if="status === 'CONFIRMED'" width="38" height="38" viewBox="0 0 14 14" fill="none"><path class="draw" d="M3 7.4 5.8 10 11 4.2" stroke="#333" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" /></svg>
          <RotateCcw v-else-if="status === 'CANCELLED'" :size="34" class="text-[#333] spin-once" />
          <Hourglass v-else :size="34" class="text-[#EF8007] tilt" />
        </div>
      </div>
      <h1 class="mt-5 text-[28px] leading-8 font-bold text-[#333] rise" style="animation-delay: .12s">{{ finalTitle }}</h1>
      <p class="mt-2 text-[15px] leading-5 text-[#9299A2]">
        <template v-if="status === 'CONFIRMED'">Билеты и ваучеры — в разделе «Поездки». Кэшбэк придёт после поездки</template>
        <template v-else-if="status === 'CANCELLED'">{{ order.failure_reason || 'Заказ отменён' }}</template>
        <template v-else>Обычно это занимает до 2 часов. Напишем в чат и пришлём пуш</template>
      </p>

      <div class="mt-5 rounded-3xl bg-white p-4 shadow-[var(--tb-shadow-panel)] text-left space-y-3 rise" style="animation-delay: .25s">
        <template v-if="status === 'REQUIRES_ATTENTION'">
          <div v-for="s in latest" :key="s.id" class="flex gap-3">
            <StepDot :status="s.status" class="mt-0.5" />
            <div><div class="text-[15px] font-medium text-[#333]">{{ stepTitle(s) }}</div><div v-if="stepNote(s).text" class="text-[13px] leading-4" :class="noteCls[stepNote(s).tone]">{{ stepNote(s).text }}</div></div>
          </div>
        </template>
        <template v-else>
          <div v-for="s in bookings" :key="s.id" class="flex items-center gap-3">
            <TbIcon v-if="s.type === 'FLIGHT' || s.type === 'HOTEL'" :name="s.type === 'FLIGHT' ? 'plane' : 'hotel'" :size="22" class="text-[#333]" />
            <component :is="typeIcon[s.type]" v-else :size="20" class="text-[#333] shrink-0" />
            <div class="flex-1 min-w-0 text-[15px] text-[#333] truncate">{{ s.type === 'FLIGHT' && status === 'CONFIRMED' ? 'Авиабилет выписан' : (s.title || s.label).replace(/\s*★+$/, '') }}</div>
            <div class="text-[13px] whitespace-nowrap flex items-center gap-1.5" :class="s.status === 'CONFIRMED' ? 'text-[#333]' : 'text-[#9299A2]'">
              <span class="size-2 rounded-full" :class="s.status === 'CONFIRMED' ? 'bg-[#00B92D]' : 'bg-[#C6CAD0]'" />
              {{ s.status === 'CONFIRMED' ? 'Подтверждено' : s.status === 'COMPENSATED' ? 'Резерв снят' : s.status === 'FAILED' ? 'Не подтвердил' : 'Не понадобилось' }}
            </div>
          </div>
        </template>
      </div>

      <div v-if="status === 'CONFIRMED'" class="mt-3 rounded-3xl bg-white p-4 shadow-[var(--tb-shadow-panel)] text-left space-y-2 text-[15px] rise" style="animation-delay: .4s">
        <div class="flex justify-between text-[#9299A2]"><span>Заблокировали</span><span class="text-[#333] tnum">{{ money(order.hold_amount) }}</span></div>
        <div class="flex justify-between items-baseline text-[#9299A2]"><span>Списали</span><span class="text-[22px] font-bold text-[#333] tnum">{{ money(shownCaptured) }}</span></div>
        <div class="flex justify-between text-[#9299A2]"><span>Вернули блокировку</span><span class="text-[#00B92D] tnum">{{ money(order.hold_amount - (order.captured_amount ?? 0)) }}</span></div>
      </div>
      <div v-else-if="status === 'CANCELLED'" class="mt-3 rounded-3xl bg-white p-4 shadow-[var(--tb-shadow-panel)] text-left space-y-2 text-[15px] rise" style="animation-delay: .4s">
        <div class="flex justify-between text-[#9299A2]"><span>Блокировка {{ money(order.hold_amount) }}</span><span class="text-[#00B92D]">снята</span></div>
        <div class="flex justify-between items-baseline text-[#9299A2]"><span>Списано</span><span class="text-[22px] font-bold text-[#333] tnum">{{ money(penalty) }}</span></div>
        <div class="text-[13px] text-[#9299A2]">{{ penalty ? 'Штраф авиакомпании за выписанный билет' : 'Деньги не списывались — возврат не нужен' }}</div>
      </div>
      <div v-else class="mt-3 rounded-2xl bg-[rgba(0,16,36,.03)] p-4 text-left flex gap-3 text-[14px] text-[#333]">
        <Lock :size="20" class="shrink-0" /> {{ paymentReleased ? 'Деньги в безопасности: блокировка на карте уже снята, ничего не списано' : 'Деньги в безопасности: сумма заблокирована, а не списана' }}
      </div>
    </div>

    <JuryPanel v-if="order" :order-id="order.id" :events="events" :created-at="order.created_at" />

    <template #bottom>
      <div v-if="order" class="px-4 pt-2 pb-4 bg-white space-y-2">
        <template v-if="status === 'CONFIRMED'">
          <button class="tap w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer" @click="router.push('/trips')">В Поездки</button>
          <button class="tap w-full h-14 rounded-2xl bg-[rgba(0,16,36,.03)] text-[17px] font-medium text-[#333] cursor-pointer" @click="router.push('/')">На главную</button>
        </template>
        <button v-else-if="status === 'CANCELLED'" class="tap w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer" @click="router.push('/trip/new')">Подобрать другую поездку</button>
        <button v-else-if="status === 'REQUIRES_ATTENTION'" class="tap w-full h-14 rounded-2xl bg-[rgba(0,16,36,.03)] text-[17px] font-medium text-[#333] cursor-pointer" @click="toasts.info('Чат поддержки вне прототипа', 'Заказ уже в очереди оператора — см. «Панель инженера → Оператор»')">Написать в поддержку</button>
        <button v-else class="tap w-full h-14 rounded-2xl bg-[rgba(0,16,36,.03)] text-[17px] font-medium text-[#333] cursor-pointer disabled:opacity-40" :disabled="busy || status === 'COMPENSATING'" @click="cancel">Отменить заказ</button>
      </div>
    </template>

    <Sheet v-model="sheet" :dismissible="false">
      <template v-if="order?.offer">
        <div class="text-[20px] font-bold text-[#333]">Отель больше недоступен</div>
        <p class="mt-1 text-[15px] leading-5 text-[#333]">«{{ failedHotel?.title?.replace(/\s*★+$/, '') || 'Отель' }}» не подтвердил номер на ваши даты. Подобрали похожий рядом.</p>
        <div class="mt-4 grid grid-cols-2 gap-2">
          <div class="rounded-2xl bg-[rgba(0,16,36,.03)] p-3 opacity-70">
            <span class="inline-flex rounded-md bg-[#0010240F] px-1.5 text-[12px] text-[#9299A2]">Нет мест</span>
            <div class="mt-1 text-[16px] font-medium text-[#9299A2] line-through decoration-1">{{ failedHotel?.title?.replace(/\s*★+$/, '') }}</div>
            <div class="mt-1 text-[16px] text-[#9299A2] tnum">{{ money(failedHotel?.price) }}</div>
          </div>
          <div class="rounded-2xl border-2 border-[#FFDD2D] p-3">
            <span class="inline-flex rounded-md bg-[#FFDD2D] px-1.5 text-[12px] font-medium text-[#333]">Похожий</span>
            <div class="mt-1 text-[16px] font-bold text-[#333]">{{ order.offer.name }}</div>
            <div class="text-[12px] text-[#9299A2]">{{ order.offer.stars }}★ · {{ order.offer.district || order.offer.subtitle }} · {{ order.offer.rating }}</div>
            <div class="mt-1 text-[16px] font-bold text-[#333] tnum">{{ money(order.offer.price) }}</div>
          </div>
        </div>
        <div class="mt-3 flex gap-2 text-[13px] text-[#9299A2]">
          <Clock :size="16" class="shrink-0 mt-0.5" />
          <span>Держим номер {{ left ?? '' }}<template v-if="order.offer.price_diff"> · доплата {{ money(order.offer.price_diff) }} — в пределах блокировки</template></span>
        </div>
        <button class="mt-4 w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer disabled:opacity-60" :disabled="busy" @click="decide(true)">Заменить отель</button>
        <button class="mt-3 w-full text-center text-[15px] text-[#428BF9] cursor-pointer" :disabled="busy" @click="decide(false)">{{ order.strategy === 'HOLD_THEN_CONFIRM' ? 'Отменить всю поездку — без штрафа' : 'Отменить всю поездку' }}</button>
      </template>
    </Sheet>
  </Screen>
</template>

<style scoped>
.row-move, .row-enter-active { transition: all .3s ease; }
@keyframes rise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
.rise { animation: rise .5s cubic-bezier(.2, .8, .2, 1) both; }
@keyframes spin-once { from { transform: rotate(0); } to { transform: rotate(-360deg); } }
.spin-once { animation: spin-once .9s .2s cubic-bezier(.3, .7, .3, 1) both; }
@keyframes tilt { 0%, 100% { transform: rotate(0); } 50% { transform: rotate(180deg); } }
.tilt { animation: tilt 2.4s ease-in-out infinite; }
.row-enter-from { opacity: 0; transform: translateY(6px); }

</style>
