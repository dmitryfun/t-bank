// Черновик поездки в мобильном клиенте: параметры, найденные предложения и выбор пользователя.
// Живёт в sessionStorage, чтобы обновление страницы не сбрасывало корзину.
import { defineStore } from 'pinia'
import { api, type City, type Offer, type SearchResult, type Strategy } from '../api'
import { addDays, hash, stableStringify, uuid } from '../utils/format'

const KEY = 't-trips:client-draft'
const TRIPS = 't-trips:my-trips'

export interface Draft {
  from: string
  to: string
  date_from: string
  date_to: string
  travelers: number
  withTransfer: boolean
  withInsurance: boolean
  result: SearchResult | null
  flightId: string | null
  hotelId: string | null
  transferId: string | null
  insuranceId: string | null
  strategy: Strategy
  scenario: string
  /** Сессия оформления: новая на каждый «Собрать поездку». Повторная оплата той же корзины → тот же ключ. */
  checkout: string
}

function fresh(): Draft {
  return {
    from: 'OMS', to: 'AER', date_from: addDays(12), date_to: addDays(19), travelers: 1,
    withTransfer: true, withInsurance: false,
    result: null, flightId: null, hotelId: null, transferId: null, insuranceId: null,
    strategy: 'HOLD_THEN_CONFIRM', scenario: 'happy', checkout: uuid(),
  }
}

function load(): Draft {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (raw) return { ...fresh(), ...(JSON.parse(raw) as Partial<Draft>) }
  } catch { /* пустой черновик */ }
  return fresh()
}

export const CITIES_FALLBACK: City[] = [
  { code: 'OMS', name: 'Омск' }, { code: 'AER', name: 'Сочи' }, { code: 'MOW', name: 'Москва' },
  { code: 'LED', name: 'Санкт-Петербург' }, { code: 'KZN', name: 'Казань' }, { code: 'KGD', name: 'Калининград' },
]

export const useDraft = defineStore('client-draft', {
  state: () => ({ d: load(), cities: CITIES_FALLBACK as City[] }),
  getters: {
    cityName: (s) => (code: string) => s.cities.find((c) => c.code === code)?.name ?? code,
    flight: (s): Offer | null => s.d.result?.flights.find((o) => o.id === s.d.flightId) ?? null,
    hotel: (s): Offer | null => s.d.result?.hotels.find((o) => o.id === s.d.hotelId) ?? null,
    transfer: (s): Offer | null => (s.d.withTransfer ? s.d.result?.transfers.find((o) => o.id === s.d.transferId) ?? null : null),
    insurance: (s): Offer | null => (s.d.withInsurance ? s.d.result?.insurances.find((o) => o.id === s.d.insuranceId) ?? null : null),
  },
  actions: {
    save() { sessionStorage.setItem(KEY, JSON.stringify(this.d)) },
    async loadCities() {
      try { const c = await api.cities(); if (c.length) this.cities = c } catch { /* остаётся запасной список */ }
    },
    async search() {
      const d = this.d
      const r = await api.search({ from: d.from, to: d.to, date_from: d.date_from, date_to: d.date_to, travelers: d.travelers })
      d.result = { flights: r.flights ?? [], hotels: r.hotels ?? [], transfers: r.transfers ?? [], insurances: r.insurances ?? [] }
      d.flightId = d.result.flights[0]?.id ?? null
      d.hotelId = d.result.hotels[0]?.id ?? null
      d.transferId = d.result.transfers[0]?.id ?? null
      d.insuranceId = d.result.insurances[0]?.id ?? null
      d.checkout = uuid()
      this.save()
    },
  },
})

/** Idempotency-Key: одна сессия оформления + один состав корзины = один ключ, сколько ни нажимай «Оплатить». */
export function checkoutKey(d: Draft, body: unknown): string {
  return `${d.checkout}:${hash(stableStringify(body))}`
}

/** Поездки, оформленные с этого устройства (у прототипа нет входа в аккаунт). */
export function myTrips(): string[] {
  try { return JSON.parse(localStorage.getItem(TRIPS) || '[]') as string[] } catch { return [] }
}
export function rememberTrip(id: string) {
  const list = [id, ...myTrips().filter((x) => x !== id)].slice(0, 30)
  localStorage.setItem(TRIPS, JSON.stringify(list))
}

const MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']
/** «12–19 декабря» или «28 декабря – 4 января». */
export function dateRange(a: string, b: string): string {
  const [, m1, d1] = a.split('-').map(Number)
  const [, m2, d2] = b.split('-').map(Number)
  if (!m1 || !m2) return '—'
  return m1 === m2 ? `${d1}–${d2} ${MONTHS[m1 - 1]}` : `${d1} ${MONTHS[m1 - 1]} – ${d2} ${MONTHS[m2 - 1]}`
}

export function travelersLabel(n: number): string {
  return n === 1 ? '1 взрослый' : `${n} взрослых`
}
