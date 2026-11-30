<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import {
  Plane, Hotel, Car, ShieldCheck, Search, Star, MapPin, Luggage, Users, ArrowLeftRight, Check, Sparkles,
  LoaderCircle, Lock, Copy, Info, Minus, Plus,
} from 'lucide-vue-next'
import { api, type City, type CreateOrderBody, type Offer, type ReplacementPolicy, type SearchResult, type Strategy } from '../api'
import { addDays, duration, humanDate, money, nightsBetween, plural } from '../utils/format'
import { idempotencyKeyFor, peekKey } from '../utils/idempotency'
import { useToasts } from '../stores/toast'
import { useDemo } from '../stores/demo'
import Money from '../components/Money.vue'

const router = useRouter()
const toasts = useToasts()
const { enabled: demo } = storeToRefs(useDemo())

const cities = ref<City[]>([
  { code: 'OMS', name: 'Омск' }, { code: 'AER', name: 'Сочи' },
])
const trip = reactive({ from: 'OMS', to: 'AER', date_from: addDays(14), date_to: addDays(21), travelers: 1 })
const result = ref<SearchResult | null>(null)
const searchedTrip = ref<typeof trip | null>(null)
const loading = ref(false)
const submitting = ref(false)

const flightId = ref<string | null>(null)
const hotelId = ref<string | null>(null)
const transferId = ref<string | null>(null)
const insuranceId = ref<string | null>(null)
const strategy = ref<Strategy>('HOLD_THEN_CONFIRM')
const policy = ref<ReplacementPolicy>('ASK')

const nights = computed(() => nightsBetween(trip.date_from, trip.date_to))
const cityName = (c: string) => cities.value.find((x) => x.code === c)?.name ?? c

onMounted(async () => {
  try {
    const list = await api.cities()
    if (Array.isArray(list) && list.length) cities.value = list
  } catch (e) {
    toasts.error('Не удалось загрузить города', e)
  }
  search()
})

function swap() { [trip.from, trip.to] = [trip.to, trip.from] }

async function search() {
  if (trip.from === trip.to) return toasts.warning('Города совпадают', 'Выберите разные города вылета и прилёта')
  if (nights.value < 1) return toasts.warning('Проверьте даты', 'Дата обратно должна быть позже даты туда')
  loading.value = true
  try {
    const r = await api.search({ ...trip })
    result.value = { flights: r.flights ?? [], hotels: r.hotels ?? [], transfers: r.transfers ?? [], insurances: r.insurances ?? [] }
    searchedTrip.value = { ...trip }
    flightId.value = r.flights?.[0]?.id ?? null
    hotelId.value = r.hotels?.[0]?.id ?? null
    transferId.value = r.transfers?.[0]?.id ?? null
    insuranceId.value = r.insurances?.[0]?.id ?? null
  } catch (e) {
    toasts.error('Поиск не удался', e)
  } finally {
    loading.value = false
  }
}

const find = (list: Offer[] | undefined, id: string | null) => (id ? list?.find((o) => o.id === id) ?? null : null)
const flight = computed(() => find(result.value?.flights, flightId.value))
const hotel = computed(() => find(result.value?.hotels, hotelId.value))
const transfer = computed(() => find(result.value?.transfers, transferId.value))
const insurance = computed(() => find(result.value?.insurances, insuranceId.value))

const total = computed(() => [flight.value, hotel.value, transfer.value, insurance.value].reduce((s, o) => s + (o?.price ?? 0), 0))
const hold = computed(() => Math.ceil((total.value * 1.15) / 100) * 100)
const ready = computed(() => !!flight.value && !!hotel.value && !!searchedTrip.value)

const body = computed<CreateOrderBody | null>(() => {
  if (!ready.value || !searchedTrip.value) return null
  return {
    trip: { ...searchedTrip.value },
    flight_id: flightId.value!,
    hotel_id: hotelId.value!,
    transfer_id: transferId.value,
    insurance_id: insuranceId.value,
    strategy: strategy.value,
    replacement_policy: policy.value,
  }
})
const currentKey = ref<string | null>(null)
watch(body, (b) => (currentKey.value = b ? peekKey(b) : null), { immediate: true })

async function pay() {
  if (!body.value) return
  submitting.value = true
  const { key } = idempotencyKeyFor(body.value)
  currentKey.value = key
  try {
    const r = await api.createOrder(body.value, key)
    if (r.replayed) toasts.info('Повторный запрос: возвращён тот же заказ', 'Дубль не создан — сработал ключ идемпотентности')
    router.push(`/orders/${r.order_id}`)
  } catch (e) {
    toasts.error('Не удалось оформить заказ', e)
  } finally {
    submitting.value = false
  }
}

async function payTriple() {
  if (!body.value) return
  submitting.value = true
  const { key } = idempotencyKeyFor(body.value)
  currentKey.value = key
  const b = body.value
  const res = await Promise.allSettled([0, 1, 2].map(() => api.createOrder(b, key)))
  submitting.value = false
  const ok = res.filter((r): r is PromiseFulfilledResult<Awaited<ReturnType<typeof api.createOrder>>> => r.status === 'fulfilled').map((r) => r.value)
  const ids = new Set(ok.map((r) => r.order_id))
  const fails = res.length - ok.length
  if (!ok.length) {
    const first = res.find((r) => r.status === 'rejected') as PromiseRejectedResult | undefined
    return toasts.error('Запросы не прошли', first?.reason)
  }
  const replayed = ok.filter((r) => r.replayed).length
  toasts.success(
    `3 запроса → ${ids.size} ${plural(ids.size, 'заказ', 'заказа', 'заказов')}`,
    `создан: ${ok.length - replayed}, повторов с тем же ключом: ${replayed}${fails ? `, отклонено: ${fails}` : ''}`,
  )
  router.push(`/orders/${ok[0].order_id}`)
}

const strategies: { code: Strategy; title: string; desc: string; badge?: string }[] = [
  { code: 'HOLD_THEN_CONFIRM', title: 'Сначала резерв, выписка в конце', desc: 'Отказ отеля не стоит штрафа: билет выписываем, только когда подтверждено всё', badge: 'рекомендуем' },
  { code: 'SEQUENTIAL', title: 'Сразу выписывать билет', desc: 'Быстрее фиксирует цену, но при отмене возможен штраф авиакомпании' },
]
const policies: { code: ReplacementPolicy; title: string; desc: string }[] = [
  { code: 'ASK', title: 'Предложить замену', desc: 'Покажем похожий отель и спросим' },
  { code: 'AUTO', title: 'Заменить автоматически', desc: 'На похожий, в пределах резерва' },
  { code: 'NONE', title: 'Отменить поездку', desc: 'Вернём деньги без штрафа' },
]
</script>

<template>
  <div class="max-w-[1240px] mx-auto px-4 lg:px-6 pt-6 pb-36 lg:pb-12">
    <!-- Hero + form -->
    <section class="relative overflow-hidden rounded-[32px] bg-ink text-white p-5 sm:p-8">
      <div class="absolute -right-24 -top-24 size-80 rounded-full bg-ty/20 blur-3xl pointer-events-none" />
      <div class="absolute right-8 top-8 hidden md:flex items-center gap-2 text-white/40 text-sm"><Sparkles :size="16" /> один заказ — четыре поставщика</div>
      <h1 class="text-3xl sm:text-[44px] font-extrabold tracking-tight leading-[1.05]">Соберите поездку<br class="sm:hidden" /> <span class="text-ty">целиком</span></h1>
      <p class="mt-2 text-white/60 max-w-xl">Перелёт, гостиница, трансфер и страховка — одной оплатой. Если что-то пойдёт не так, всё отменим сами.</p>

      <form class="mt-6 grid grid-cols-2 lg:grid-cols-12 gap-2 bg-white rounded-3xl p-2 text-ink" @submit.prevent="search">
        <div class="col-span-2 lg:col-span-4 flex items-end gap-1 relative">
          <label class="flex-1 min-w-0">
            <span class="label px-1 pt-1">Откуда</span>
            <select v-model="trip.from" class="input font-semibold cursor-pointer">
              <option v-for="c in cities" :key="c.code" :value="c.code">{{ c.name }}</option>
            </select>
          </label>
          <button type="button" class="mb-1.5 size-9 shrink-0 grid place-items-center rounded-full bg-bg hover:bg-line cursor-pointer" title="Поменять местами" @click="swap"><ArrowLeftRight :size="16" /></button>
          <label class="flex-1 min-w-0">
            <span class="label px-1 pt-1">Куда</span>
            <select v-model="trip.to" class="input font-semibold cursor-pointer">
              <option v-for="c in cities" :key="c.code" :value="c.code">{{ c.name }}</option>
            </select>
          </label>
        </div>
        <label class="lg:col-span-2"><span class="label px-1 pt-1">Туда</span><input v-model="trip.date_from" type="date" class="input font-semibold" /></label>
        <label class="lg:col-span-2"><span class="label px-1 pt-1">Обратно</span><input v-model="trip.date_to" type="date" class="input font-semibold" /></label>
        <div class="lg:col-span-2">
          <span class="label px-1 pt-1">Путешественники</span>
          <div class="input flex items-center justify-between !px-2">
            <button type="button" class="size-8 grid place-items-center rounded-xl hover:bg-white cursor-pointer disabled:opacity-30" :disabled="trip.travelers <= 1" @click="trip.travelers--"><Minus :size="16" /></button>
            <span class="font-semibold flex items-center gap-1.5"><Users :size="16" class="text-muted" />{{ trip.travelers }}</span>
            <button type="button" class="size-8 grid place-items-center rounded-xl hover:bg-white cursor-pointer disabled:opacity-30" :disabled="trip.travelers >= 4" @click="trip.travelers++"><Plus :size="16" /></button>
          </div>
        </div>
        <div class="col-span-2 lg:col-span-2 flex items-end">
          <button type="submit" class="btn btn-primary w-full h-12" :disabled="loading">
            <LoaderCircle v-if="loading" :size="18" class="animate-spin" /><Search v-else :size="18" /> Найти
          </button>
        </div>
      </form>
    </section>

    <div class="mt-6 grid lg:grid-cols-[1fr_380px] gap-6 items-start">
      <div class="space-y-6 min-w-0">
        <!-- Skeleton -->
        <template v-if="loading && !result">
          <div v-for="i in 3" :key="i" class="skeleton h-40" />
        </template>

        <div v-if="!loading && !result" class="card p-8 text-center text-muted">
          Укажите направление и даты и нажмите «Найти»
        </div>

        <template v-if="result">
          <!-- Flights -->
          <section>
            <h2 class="flex items-center gap-2 text-xl font-bold mb-3"><span class="grid place-items-center size-8 rounded-xl bg-ty"><Plane :size="17" /></span> Перелёт
              <span class="text-sm font-medium text-muted ml-1">{{ cityName(searchedTrip!.from) }} → {{ cityName(searchedTrip!.to) }}, {{ humanDate(searchedTrip!.date_from) }}</span></h2>
            <div class="grid sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2 gap-3">
              <button
                v-for="f in result.flights" :key="f.id" type="button"
                class="card p-4 text-left transition border-2 cursor-pointer hover:shadow-[var(--shadow-lift)]"
                :class="flightId === f.id ? 'border-ink' : 'border-transparent'"
                @click="flightId = f.id"
              >
                <div class="flex items-start justify-between gap-3">
                  <div class="min-w-0">
                    <div class="font-semibold truncate">{{ f.airline ?? f.title }}</div>
                    <div class="text-xs text-muted">{{ f.flight_no }} · {{ f.subtitle }}</div>
                  </div>
                  <span class="size-6 rounded-full grid place-items-center shrink-0 transition" :class="flightId === f.id ? 'bg-ink text-ty' : 'bg-bg'"><Check v-if="flightId === f.id" :size="14" :stroke-width="3" /></span>
                </div>
                <div class="mt-3 flex items-end justify-between gap-2">
                  <div>
                    <div class="text-2xl font-bold tnum">{{ f.depart ?? '—' }}</div>
                    <div class="text-xs text-muted flex items-center gap-2 mt-0.5">
                      <span>в пути {{ duration(f.duration_min) }}</span>
                      <span class="inline-flex items-center gap-1" :class="f.baggage ? 'text-emerald-600' : ''"><Luggage :size="13" />{{ f.baggage ? 'с багажом' : 'без багажа' }}</span>
                    </div>
                  </div>
                  <div class="text-lg font-bold"><Money :value="f.price" /></div>
                </div>
              </button>
            </div>
          </section>

          <!-- Hotels -->
          <section>
            <h2 class="flex items-center gap-2 text-xl font-bold mb-3"><span class="grid place-items-center size-8 rounded-xl bg-ty"><Hotel :size="17" /></span> Гостиница
              <span class="text-sm font-medium text-muted ml-1">{{ nights }} {{ plural(nights, 'ночь', 'ночи', 'ночей') }}</span></h2>
            <div class="grid sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2 gap-3">
              <button
                v-for="h in result.hotels" :key="h.id" type="button"
                class="card p-4 text-left transition border-2 cursor-pointer hover:shadow-[var(--shadow-lift)]"
                :class="hotelId === h.id ? 'border-ink' : 'border-transparent'"
                @click="hotelId = h.id"
              >
                <div class="flex items-start justify-between gap-3">
                  <div class="min-w-0">
                    <div class="flex items-center gap-0.5 text-ty-dark">
                      <Star v-for="i in (h.stars ?? 0)" :key="i" :size="13" fill="currentColor" />
                    </div>
                    <div class="font-semibold mt-0.5 truncate">{{ h.name ?? h.title }}</div>
                    <div class="text-xs text-muted flex items-center gap-1 mt-0.5"><MapPin :size="12" />{{ h.district ?? h.subtitle }}</div>
                  </div>
                  <div class="flex flex-col items-end gap-2 shrink-0">
                    <span class="size-6 rounded-full grid place-items-center transition" :class="hotelId === h.id ? 'bg-ink text-ty' : 'bg-bg'"><Check v-if="hotelId === h.id" :size="14" :stroke-width="3" /></span>
                    <span v-if="h.rating" class="rounded-lg bg-emerald-500 text-white text-xs font-bold px-1.5 py-0.5 tnum">{{ Number(h.rating).toFixed(1) }}</span>
                  </div>
                </div>
                <div class="mt-3 flex items-end justify-between gap-2">
                  <div class="text-xs text-muted">
                    <span v-if="h.price_per_night"><Money :value="h.price_per_night" /> / ночь</span>
                    <span v-if="h.rooms"> · {{ h.rooms }} {{ plural(h.rooms, 'номер', 'номера', 'номеров') }}</span>
                  </div>
                  <div class="text-right">
                    <div class="text-lg font-bold"><Money :value="h.price" /></div>
                    <div class="text-[11px] text-muted">за {{ h.nights ?? nights }} {{ plural(h.nights ?? nights, 'ночь', 'ночи', 'ночей') }}</div>
                  </div>
                </div>
              </button>
            </div>
          </section>

          <!-- Transfer -->
          <section class="card p-5">
            <h2 class="flex items-center gap-2 text-lg font-bold mb-3"><span class="grid place-items-center size-8 rounded-xl bg-bg"><Car :size="17" /></span> Трансфер <span class="text-sm font-medium text-muted">по желанию</span></h2>
            <div class="flex flex-wrap gap-2">
              <button type="button" class="chip" :class="transferId === null ? 'bg-ink text-white' : 'bg-bg hover:bg-line'" @click="transferId = null">Без трансфера</button>
              <button
                v-for="t in result.transfers" :key="t.id" type="button" class="chip !h-auto py-1.5"
                :class="transferId === t.id ? 'bg-ink text-white' : 'bg-bg hover:bg-line'" @click="transferId = t.id"
              >
                <span>{{ t.title }}</span>
                <span class="opacity-60" v-if="t.subtitle">· {{ t.subtitle }}</span>
                <span class="font-bold"><Money :value="t.price" /></span>
              </button>
            </div>
          </section>

          <!-- Insurance -->
          <section class="card p-5">
            <h2 class="flex items-center gap-2 text-lg font-bold mb-3"><span class="grid place-items-center size-8 rounded-xl bg-bg"><ShieldCheck :size="17" /></span> Страховка <span class="text-sm font-medium text-muted">по желанию</span></h2>
            <div class="grid sm:grid-cols-3 gap-2">
              <button type="button" class="rounded-2xl p-3 text-left border-2 transition cursor-pointer" :class="insuranceId === null ? 'border-ink bg-white' : 'border-transparent bg-bg hover:bg-line'" @click="insuranceId = null">
                <div class="font-semibold text-sm">Без страховки</div><div class="text-xs text-muted">0 ₽</div>
              </button>
              <button
                v-for="i in result.insurances" :key="i.id" type="button" class="rounded-2xl p-3 text-left border-2 transition cursor-pointer"
                :class="insuranceId === i.id ? 'border-ink bg-white' : 'border-transparent bg-bg hover:bg-line'" @click="insuranceId = i.id"
              >
                <div class="font-semibold text-sm">{{ i.title }}</div>
                <div class="text-xs text-muted line-clamp-2">{{ i.subtitle }}</div>
                <div class="text-sm font-bold mt-1"><Money :value="i.price" /></div>
              </button>
            </div>
          </section>

          <!-- Settings -->
          <section class="card p-5">
            <h2 class="text-lg font-bold">Как оформлять</h2>
            <div class="mt-3 grid sm:grid-cols-2 gap-2">
              <button
                v-for="s in strategies" :key="s.code" type="button"
                class="relative rounded-2xl p-4 text-left border-2 transition cursor-pointer"
                :class="strategy === s.code ? 'border-ink bg-white' : 'border-transparent bg-bg hover:bg-line'" @click="strategy = s.code"
              >
                <span v-if="s.badge" class="absolute top-3 right-3 rounded-md bg-ty text-[10px] font-bold px-1.5 leading-4 uppercase">{{ s.badge }}</span>
                <div class="font-semibold pr-20">{{ s.title }}</div>
                <div class="text-xs text-muted mt-1">{{ s.desc }}</div>
              </button>
            </div>
            <div class="mt-5 text-sm font-semibold">Если гостиница откажет</div>
            <div class="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button
                v-for="p in policies" :key="p.code" type="button" class="rounded-2xl p-3 text-left border-2 transition cursor-pointer"
                :class="policy === p.code ? 'border-ink bg-white' : 'border-transparent bg-bg hover:bg-line'" @click="policy = p.code"
              >
                <div class="font-semibold text-sm">{{ p.title }}</div>
                <div class="text-xs text-muted mt-0.5">{{ p.desc }}</div>
              </button>
            </div>
          </section>
        </template>
      </div>

      <!-- Summary (desktop sticky) -->
      <aside class="hidden lg:block sticky top-20">
        <div class="card p-5">
          <div class="text-sm text-muted">Ваша поездка</div>
          <div class="text-xl font-bold mt-0.5">{{ cityName(trip.from) }} → {{ cityName(trip.to) }}</div>
          <div class="text-sm text-muted">{{ humanDate(trip.date_from) }} — {{ humanDate(trip.date_to) }} · {{ trip.travelers }} {{ plural(trip.travelers, 'путешественник', 'путешественника', 'путешественников') }}</div>

          <ul class="mt-4 space-y-2.5 text-sm">
            <li class="flex items-start gap-2.5"><Plane :size="16" class="mt-0.5 text-muted shrink-0" /><span class="flex-1 min-w-0 truncate">{{ flight ? `${flight.airline ?? flight.title} ${flight.flight_no ?? ''}` : 'Перелёт не выбран' }}</span><Money v-if="flight" :value="flight.price" class="font-semibold" /></li>
            <li class="flex items-start gap-2.5"><Hotel :size="16" class="mt-0.5 text-muted shrink-0" /><span class="flex-1 min-w-0 truncate">{{ hotel ? hotel.name ?? hotel.title : 'Гостиница не выбрана' }}</span><Money v-if="hotel" :value="hotel.price" class="font-semibold" /></li>
            <li class="flex items-start gap-2.5" :class="transfer ? '' : 'text-muted'"><Car :size="16" class="mt-0.5 text-muted shrink-0" /><span class="flex-1 min-w-0 truncate">{{ transfer ? transfer.title : 'Без трансфера' }}</span><Money v-if="transfer" :value="transfer.price" class="font-semibold" /></li>
            <li class="flex items-start gap-2.5" :class="insurance ? '' : 'text-muted'"><ShieldCheck :size="16" class="mt-0.5 text-muted shrink-0" /><span class="flex-1 min-w-0 truncate">{{ insurance ? insurance.title : 'Без страховки' }}</span><Money v-if="insurance" :value="insurance.price" class="font-semibold" /></li>
          </ul>

          <div class="mt-4 pt-4 border-t border-line flex items-end justify-between">
            <span class="text-muted">Итого</span>
            <span class="text-3xl font-extrabold tracking-tight"><Money :value="total" /></span>
          </div>
          <div class="mt-2 flex gap-2 text-xs text-muted bg-bg rounded-2xl p-3">
            <Lock :size="14" class="shrink-0 mt-0.5" />
            <span>На карте временно заблокируем <b class="text-ink"><Money :value="hold" /></b> (сумма +15% на случай замены), спишем только фактическую стоимость.</span>
          </div>

          <button class="btn btn-primary w-full h-14 text-lg mt-4" :disabled="!ready || submitting" @click="pay">
            <LoaderCircle v-if="submitting" :size="20" class="animate-spin" />
            Оплатить <Money :value="total" />
          </button>
          <button v-if="demo" class="btn btn-dark w-full mt-2 h-11 text-sm" :disabled="!ready || submitting" @click="payTriple">
            <Copy :size="16" /> Оплатить ×3 (двойной клик)
          </button>
          <div v-if="demo && currentKey" class="mt-3 text-[11px] text-muted font-mono flex items-start gap-1.5 break-all">
            <Info :size="12" class="shrink-0 mt-0.5" /> Idempotency-Key для этого состава: {{ currentKey }}
          </div>
        </div>
      </aside>
    </div>

    <!-- Mobile pay bar -->
    <div class="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-line p-3 pb-[max(.75rem,env(safe-area-inset-bottom))]">
      <div class="flex items-center justify-between text-xs text-muted px-1 mb-2">
        <span>Заблокируем <Money :value="hold" />, спишем фактическую стоимость</span>
      </div>
      <div class="flex gap-2">
        <button class="btn btn-primary flex-1 h-13 text-base" :disabled="!ready || submitting" @click="pay">
          <LoaderCircle v-if="submitting" :size="18" class="animate-spin" /> Оплатить <Money :value="total" />
        </button>
        <button v-if="demo" class="btn btn-dark h-13 px-4 text-sm" :disabled="!ready || submitting" title="Оплатить ×3 (двойной клик)" @click="payTriple">×3</button>
      </div>
    </div>
  </div>
</template>
