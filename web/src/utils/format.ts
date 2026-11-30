import type { StepStatus, StepType, Tone, OrderStatus } from '../api'

export function money(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  const n = Math.round(Number(v))
  const s = Math.abs(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
  return `${n < 0 ? '−' : ''}${s} ₽`
}

export function parseDate(s: string | null | undefined): Date | null {
  if (!s) return null
  // бэкенд может прислать время без зоны — считаем его UTC
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

const pad = (n: number, l = 2) => String(n).padStart(l, '0')

export function timeMs(s: string | null | undefined): string {
  const d = parseDate(s)
  if (!d) return '--:--:--.---'
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`
}

export function timeShort(s: string | null | undefined): string {
  const d = parseDate(s)
  if (!d) return '—'
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

export function dateTime(s: string | null | undefined): string {
  const d = parseDate(s)
  if (!d) return '—'
  return d.toLocaleString('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function humanDate(ymd: string | null | undefined): string {
  if (!ymd) return '—'
  const [y, m, d] = ymd.split('-').map(Number)
  if (!y) return ymd
  return new Date(y, m - 1, d).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })
}

export function ymd(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function addDays(n: number): string {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return ymd(d)
}

export function nightsBetween(a: string, b: string): number {
  const da = new Date(a), db = new Date(b)
  return Math.max(0, Math.round((db.getTime() - da.getTime()) / 86400000))
}

export function plural(n: number, one: string, few: string, many: string): string {
  const m10 = n % 10, m100 = n % 100
  if (m10 === 1 && m100 !== 11) return one
  if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few
  return many
}

export function duration(min: number | undefined): string {
  if (!min && min !== 0) return ''
  const h = Math.floor(min / 60), m = min % 60
  return h ? `${h} ч${m ? ` ${m} мин` : ''}` : `${m} мин`
}

/** Стабильная сериализация (сортировка ключей) + FNV-1a хэш. */
export function stableStringify(v: unknown): string {
  if (v === null || typeof v !== 'object') return JSON.stringify(v)
  if (Array.isArray(v)) return `[${v.map(stableStringify).join(',')}]`
  const o = v as Record<string, unknown>
  return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${stableStringify(o[k])}`).join(',')}}`
}

export function hash(s: string): string {
  let h1 = 0x811c9dc5, h2 = 0x01000193
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i)
    h1 = Math.imul(h1 ^ c, 16777619)
    h2 = Math.imul(h2 ^ c, 2246822519)
  }
  return (h1 >>> 0).toString(16).padStart(8, '0') + (h2 >>> 0).toString(16).padStart(8, '0')
}

export function uuid(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

export const STEP_LABELS: Record<StepType, string> = {
  PAYMENT: 'Блокировка средств',
  FLIGHT: 'Авиабилет',
  HOTEL: 'Гостиница',
  TRANSFER: 'Трансфер',
  INSURANCE: 'Страховка',
  TICKET_ISSUE: 'Выписка билета',
  CAPTURE: 'Списание оплаты',
}

export interface StatusMeta { label: string; dot: string; card: string; text: string; ring?: string; pulse?: boolean; dashed?: boolean }

export const STEP_STATUS: Record<StepStatus, StatusMeta> = {
  WAITING: { label: 'ожидает', dot: 'bg-zinc-500', card: 'bg-zinc-800/60 border-zinc-700', text: 'text-zinc-400' },
  PENDING: { label: 'в очереди', dot: 'bg-yellow-200', card: 'bg-yellow-200/10 border-yellow-200/40', text: 'text-yellow-100' },
  IN_PROGRESS: { label: 'запрос…', dot: 'bg-ty', card: 'bg-ty/15 border-ty', text: 'text-ty', ring: 'rgba(255,221,45,.55)', pulse: true },
  UNKNOWN: { label: 'проверяем статус', dot: 'bg-orange-400', card: 'bg-orange-500/15 border-orange-400', text: 'text-orange-300', ring: 'rgba(251,146,60,.55)', pulse: true },
  CONFIRMED: { label: 'подтверждено', dot: 'bg-emerald-400', card: 'bg-emerald-500/15 border-emerald-400/70', text: 'text-emerald-300' },
  FAILED: { label: 'отказ', dot: 'bg-red-500', card: 'bg-red-500/15 border-red-500/70', text: 'text-red-300' },
  COMPENSATING: { label: 'отмена…', dot: 'bg-violet-400', card: 'bg-violet-500/15 border-violet-400', text: 'text-violet-300', ring: 'rgba(167,139,250,.55)', pulse: true },
  COMPENSATED: { label: 'отменено', dot: 'bg-violet-400', card: 'bg-violet-500/10 border-violet-400/60', text: 'text-violet-300' },
  COMPENSATION_FAILED: { label: 'отмена не прошла', dot: 'bg-red-500', card: 'bg-red-600/25 border-red-500', text: 'text-red-300', ring: 'rgba(239,68,68,.55)', pulse: true },
  SKIPPED: { label: 'не понадобилось', dot: 'bg-zinc-600', card: 'bg-transparent border-zinc-600 border-dashed', text: 'text-zinc-500', dashed: true },
}

export const ORDER_STATUS: Record<OrderStatus, { label: string; cls: string }> = {
  PROCESSING: { label: 'Оформляется', cls: 'bg-ty-soft text-ink' },
  AWAITING_CUSTOMER: { label: 'Ждёт решения', cls: 'bg-orange-100 text-orange-800' },
  CONFIRMED: { label: 'Подтверждён', cls: 'bg-emerald-100 text-emerald-800' },
  COMPENSATING: { label: 'Отменяется', cls: 'bg-violet-100 text-violet-800' },
  CANCELLED: { label: 'Отменён', cls: 'bg-zinc-100 text-zinc-700' },
  REQUIRES_ATTENTION: { label: 'Ручной разбор', cls: 'bg-red-100 text-red-800' },
}

export const TONE: Record<Tone, { bg: string; fg: string; soft: string; ring: string }> = {
  progress: { bg: 'bg-ty', fg: 'text-ink', soft: 'bg-ty-soft', ring: 'rgba(255,221,45,.6)' },
  success: { bg: 'bg-emerald-500', fg: 'text-white', soft: 'bg-emerald-50', ring: 'rgba(16,185,129,.5)' },
  warning: { bg: 'bg-orange-400', fg: 'text-white', soft: 'bg-orange-50', ring: 'rgba(251,146,60,.5)' },
  danger: { bg: 'bg-red-500', fg: 'text-white', soft: 'bg-red-50', ring: 'rgba(239,68,68,.5)' },
  neutral: { bg: 'bg-zinc-400', fg: 'text-white', soft: 'bg-zinc-100', ring: 'rgba(161,161,170,.5)' },
}
