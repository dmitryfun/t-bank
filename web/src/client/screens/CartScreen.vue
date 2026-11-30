<script setup lang="ts">
// F2 · Ваша поездка (корзина). Выбор вариантов, стратегия «сначала резерв», демо-сбой и оплата.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Car, ShieldCheck, ChevronRight, FlaskConical, Check } from 'lucide-vue-next'
import TbSpinner from '../ui/TbSpinner.vue'
import type { TbIconName } from '../ui/TbIcon.vue'
import { useCountUp } from '../ui/countUp'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import Toggle from '../ui/Toggle.vue'
import Sheet from '../ui/Sheet.vue'
import IconCircle from '../ui/IconCircle.vue'
import { checkoutKey, dateRange, rememberTrip, travelersLabel, useDraft } from '../draft'
import { api, type CreateOrderBody, type Offer } from '../../api'
import { money } from '../../utils/format'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const store = useDraft()
const d = store.d
const paying = ref(false)
const scenarios = ref<{ code: string; title: string }[]>([{ code: 'happy', title: 'Без сбоев' }])

onMounted(async () => {
  if (!d.result) return router.replace('/trip/new')
  try { scenarios.value = await api.scenarios() } catch { /* остаётся «без сбоев» */ }
})

type Kind = 'flight' | 'hotel' | 'transfer' | 'insurance'
const rows = computed(() => {
  const r: { kind: Kind; icon?: typeof Car; tb?: TbIconName; offer: Offer; line: string }[] = []
  const f = store.flight, h = store.hotel, t = store.transfer, i = store.insurance
  if (f) r.push({ kind: 'flight', tb: 'plane', offer: f, line: `Туда-обратно · ${f.baggage ? 'багаж 23 кг' : 'без багажа'}` })
  if (h) r.push({ kind: 'hotel', tb: 'hotel', offer: h, line: `${h.stars}★ · ${h.nights} ночей · ${h.subtitle ?? ''}` })
  if (t) r.push({ kind: 'transfer', icon: Car, offer: t, line: 'Аэропорт ⇄ отель' })
  if (i) r.push({ kind: 'insurance', icon: ShieldCheck, offer: i, line: String(i.subtitle ?? '') })
  return r
})
const title = (o: Offer) => (o.kind === 'FLIGHT' ? `${o.airline}, ${o.flight_no}` : o.kind === 'HOTEL' ? String(o.name) : o.title)
const total = computed(() => rows.value.reduce((s, r) => s + r.offer.price, 0))
const hold = computed(() => Math.ceil((total.value * 1.15) / 100) * 100)
const shownTotal = useCountUp(total)

// выбор альтернативы
const pick = ref<Kind | null>(null)
const pickList = computed<Offer[]>(() => {
  const res = d.result
  if (!res || !pick.value) return []
  return { flight: res.flights, hotel: res.hotels, transfer: res.transfers, insurance: res.insurances }[pick.value]
})
const pickedId = computed(() => (pick.value ? { flight: d.flightId, hotel: d.hotelId, transfer: d.transferId, insurance: d.insuranceId }[pick.value] : null))
function choose(o: Offer) {
  if (pick.value === 'flight') d.flightId = o.id
  if (pick.value === 'hotel') d.hotelId = o.id
  if (pick.value === 'transfer') d.transferId = o.id
  if (pick.value === 'insurance') d.insuranceId = o.id
  store.save()
  pick.value = null
}
const pickOpen = computed({ get: () => pick.value !== null, set: (v) => { if (!v) pick.value = null } })

const hold1st = computed({
  get: () => d.strategy === 'HOLD_THEN_CONFIRM',
  set: (v) => { d.strategy = v ? 'HOLD_THEN_CONFIRM' : 'SEQUENTIAL'; store.save() },
})
const scenarioOpen = ref(false)
const sentKeys = new Set<string>(JSON.parse(sessionStorage.getItem('t-trips:sent-keys') || '[]') as string[])
const scenarioTitle = computed(() => scenarios.value.find((s) => s.code === d.scenario)?.title ?? 'Без сбоев')

async function pay() {
  if (!store.flight || !store.hotel) return
  const body: CreateOrderBody = {
    trip: { from: d.from, to: d.to, date_from: d.date_from, date_to: d.date_to, travelers: d.travelers },
    flight_id: store.flight.id, hotel_id: store.hotel.id,
    transfer_id: store.transfer?.id ?? null, insurance_id: store.insurance?.id ?? null,
    strategy: d.strategy, replacement_policy: 'ASK',
  }
  paying.value = true
  try {
    const key = checkoutKey(d, body)
    const firstTry = !sentKeys.has(key)
    if (firstTry && d.scenario !== 'happy') await api.inject(d.scenario)
    sentKeys.add(key)
    const r = await api.createOrder(body, key)
    if (r.replayed) toasts.info('Этот заказ уже оформлен', 'Повторная оплата не создала второй заказ — сработал ключ идемпотентности')
    sessionStorage.setItem('t-trips:sent-keys', JSON.stringify([...sentKeys]))
    rememberTrip(r.order_id)
    d.scenario = 'happy'
    store.save()
    router.replace(`/trip/${r.order_id}`)
  } catch (e) {
    toasts.error('Не удалось оформить', e)
  } finally {
    paying.value = false
  }
}
</script>

<template>
  <Screen>
    <template #nav><NavBar title="Ваша поездка" back="/trip/new" /></template>
    <div class="px-4 pt-1 pb-6 stagger">
      <div>
        <h1 class="text-[28px] font-bold text-[#333] leading-8">{{ store.cityName(d.from) }} → {{ store.cityName(d.to) }}</h1>
        <div class="mt-1 text-[15px] text-[#9299A2]">{{ dateRange(d.date_from, d.date_to) }} · {{ travelersLabel(d.travelers) }}</div>
      </div>

      <div class="mt-5 rounded-3xl bg-white px-4 py-2 shadow-[var(--tb-shadow-panel)]">
        <button v-for="r in rows" :key="r.kind" class="tap w-full flex items-center gap-3 py-3 text-left cursor-pointer" @click="pick = r.kind">
          <IconCircle :icon="r.icon" :tb="r.tb" />
          <div class="flex-1 min-w-0">
            <div class="text-[16px] leading-5 text-[#333] font-medium line-clamp-2">{{ title(r.offer) }}</div>
            <div class="text-[13px] leading-4 text-[#9299A2] line-clamp-2">{{ r.line }}</div>
          </div>
          <div class="text-[15px] text-[#333] tnum whitespace-nowrap">{{ money(r.offer.price) }}</div>
          <ChevronRight :size="18" class="text-[#9299A2] -mr-1" />
        </button>
      </div>

      <div class="mt-4 rounded-3xl bg-white p-4 shadow-[var(--tb-shadow-panel)] flex items-center gap-3">
        <div class="flex-1">
          <div class="text-[16px] leading-5 font-medium text-[#333]">Сначала резерв, билет выписываем в конце</div>
          <div class="mt-1 text-[13px] text-[#9299A2]">{{ hold1st ? 'Если отель откажет — штраф 0 ₽' : 'Билет выпишем сразу — при отмене возможен штраф' }}</div>
        </div>
        <Toggle v-model="hold1st" />
      </div>

      <button class="mt-4 w-full rounded-3xl border border-dashed border-[#C6CAD0] p-4 flex items-center gap-3 text-left cursor-pointer" @click="scenarioOpen = true">
        <FlaskConical :size="22" class="text-[#7A5AF8] shrink-0" />
        <div class="flex-1 min-w-0">
          <div class="text-[12px] uppercase font-medium text-[#9299A2]">Для жюри · сбой у партнёра</div>
          <div class="text-[15px] text-[#333] truncate">{{ scenarioTitle }}</div>
        </div>
        <ChevronRight :size="18" class="text-[#9299A2]" />
      </button>

      <div>
        <div class="mt-5 flex items-baseline justify-between">
          <div class="text-[20px] font-bold text-[#333]">Итого</div>
          <div class="text-[22px] font-bold text-[#333] tnum">{{ money(shownTotal) }}</div>
        </div>
        <div class="mt-1 text-[13px] leading-[18px] text-[#9299A2]">Заблокируем {{ money(hold) }} на карте •• 7572 и спишем только фактическую стоимость</div>
      </div>
    </div>
    <template #bottom>
      <div class="px-4 pt-2 pb-4 bg-white">
        <button class="tap w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] flex items-center justify-center gap-2 cursor-pointer active:bg-[#FFCD33] disabled:opacity-60" :disabled="paying" @click="pay">
          <TbSpinner v-if="paying" :size="22" class="[&_circle]:stroke-[#333]" /> <template v-else>Оплатить {{ money(total) }}</template>
        </button>
      </div>
    </template>

    <Sheet v-model="pickOpen">
      <div class="text-[20px] font-bold text-[#333]">Выберите вариант</div>
      <div class="mt-3 space-y-2">
        <button
          v-for="o in pickList" :key="o.id"
          class="w-full rounded-2xl p-4 text-left flex items-center gap-3 cursor-pointer border-2 transition"
          :class="o.id === pickedId ? 'border-[#FFDD2D] bg-[#FFF8D6]' : 'border-transparent bg-[rgba(0,16,36,.03)]'"
          @click="choose(o)"
        >
          <div class="flex-1 min-w-0">
            <div class="text-[16px] font-medium text-[#333]">{{ title(o) }}</div>
            <div class="text-[13px] text-[#9299A2]">
              <template v-if="o.kind === 'FLIGHT'">вылет {{ o.depart }} · {{ o.baggage ? 'багаж 23 кг' : 'без багажа' }}</template>
              <template v-else-if="o.kind === 'HOTEL'">{{ o.stars }}★ · {{ o.subtitle }} · {{ o.rating }}</template>
              <template v-else>{{ o.subtitle }}</template>
            </div>
          </div>
          <div class="text-[15px] font-medium text-[#333] tnum">{{ money(o.price) }}</div>
          <Check v-if="o.id === pickedId" :size="20" class="text-[#333]" />
        </button>
      </div>
    </Sheet>

    <Sheet v-model="scenarioOpen">
      <div class="text-[20px] font-bold text-[#333]">Что сломать у партнёра?</div>
      <div class="mt-1 text-[14px] text-[#9299A2]">Сбой сработает один раз, на этом заказе. Клиент в жизни этого не выбирает — это пульт для демонстрации.</div>
      <div class="mt-3 space-y-2">
        <button
          v-for="s in scenarios" :key="s.code"
          class="w-full rounded-2xl px-4 h-14 text-left flex items-center gap-3 cursor-pointer border-2 transition"
          :class="s.code === d.scenario ? 'border-[#7A5AF8] bg-[#F1EDFF]' : 'border-transparent bg-[rgba(0,16,36,.03)]'"
          @click="d.scenario = s.code; store.save(); scenarioOpen = false"
        >
          <span class="flex-1 text-[15px] text-[#333]">{{ s.title }}</span>
          <Check v-if="s.code === d.scenario" :size="20" class="text-[#7A5AF8]" />
        </button>
      </div>
    </Sheet>
  </Screen>
</template>
