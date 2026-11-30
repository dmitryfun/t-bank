import { ADMIN_KEY } from './stores/admin'
// Типизированный клиент API оркестратора (/api) и имитатора поставщиков (/sim)

export type Tone = 'progress' | 'success' | 'warning' | 'danger' | 'neutral'
export type OrderStatus = 'PROCESSING' | 'AWAITING_CUSTOMER' | 'CONFIRMED' | 'COMPENSATING' | 'CANCELLED' | 'REQUIRES_ATTENTION'
export type StepType = 'PAYMENT' | 'FLIGHT' | 'HOTEL' | 'TRANSFER' | 'INSURANCE' | 'TICKET_ISSUE' | 'CAPTURE'
export type StepStatus =
  | 'WAITING' | 'PENDING' | 'IN_PROGRESS' | 'UNKNOWN' | 'CONFIRMED' | 'FAILED'
  | 'COMPENSATING' | 'COMPENSATED' | 'COMPENSATION_FAILED' | 'SKIPPED'
export type Strategy = 'HOLD_THEN_CONFIRM' | 'SEQUENTIAL'
export type ReplacementPolicy = 'ASK' | 'AUTO' | 'NONE'
export type EventLevel = 'info' | 'success' | 'warning' | 'error'

export interface City { code: string; name: string }

export interface Offer {
  id: string
  kind: string
  supplier: string
  title: string
  subtitle?: string
  price: number
  // flights
  airline?: string
  flight_no?: string
  depart?: string
  duration_min?: number
  baggage?: boolean
  // hotels
  name?: string
  stars?: number
  rating?: number
  district?: string
  nights?: number
  rooms?: number
  price_per_night?: number
  price_diff?: number
  [k: string]: unknown
}

export interface SearchResult { flights: Offer[]; hotels: Offer[]; transfers: Offer[]; insurances: Offer[] }

export interface Trip { from: string; to: string; date_from: string; date_to: string; travelers: number }

export interface CreateOrderBody {
  trip: Trip
  flight_id: string
  hotel_id: string
  transfer_id: string | null
  insurance_id: string | null
  strategy: Strategy
  replacement_policy: ReplacementPolicy
}

export interface CreateOrderResp { order_id: string; status: OrderStatus; replayed: boolean }

export interface ClientStatus { title: string; subtitle?: string | null; tone: Tone }

export interface Step {
  id: string | number
  type: StepType
  label: string
  revision: number
  seq: number
  critical: boolean
  status: StepStatus
  price: number
  title: string
  supplier: string
  supplier_ref: string | null
  attempts: number
  comp_attempts: number
  last_error: string | null
  penalty: number
  abandoned: boolean
  locked_by: string | null
  updated_at: string
  client_status: string | ClientStatus
}

export interface Order {
  id: string
  status: OrderStatus
  client_status: ClientStatus
  strategy: Strategy
  replacement_policy: ReplacementPolicy
  trip: Trip & { from_name?: string; to_name?: string }
  total_amount: number
  hold_amount: number
  captured_amount: number | null
  penalty_amount: number
  failure_reason: string | null
  offer: Offer | null
  decision_deadline_at: string | null
  idempotency_key: string
  created_at: string
  updated_at: string
  steps: Step[]
}

export interface OrderEvent {
  id: number
  order_id: string
  step_id: string | number | null
  step_type: StepType | null
  type: string
  level: EventLevel
  message: string
  actor: string
  payload: unknown
  created_at: string
}

export interface Worker { worker_id: string; started_at: string; last_seen: string; alive: boolean; steps_done: number }

export interface Stats {
  total: number
  orders_by_status: Record<string, number>
  invariants: { checked: number; ok: boolean; violations: { order_id: string; message: string }[]; duplicates: number; orphans: number }
  unknown_resolved: number
  takeovers: number
  avg_confirm_seconds: number | null
  supplier_summary: unknown
}

export interface ChaosRun { running: boolean; total: number; created: number; finished: number; started_at: string | null; finished_at: string | null }

export interface SimMeta {
  suppliers: { code: string; name: string }[]
  ops: string[]
  modes: { code: string; name: string }[]
  presets: { code: string; title: string; desc: string }[]
}

export interface ChaosRule { supplier: string; op: string; mode: string; remaining: number | null; probability: number; delay_ms: number }

export interface Booking {
  booking_id: string; supplier: string; idempotency_key: string; order_ref: string; title: string
  status: string; amount: number; penalty: number; charged: number; created_at: string
}
export interface SupplierRequest {
  id: number; supplier: string; op: string; idempotency_key: string; order_ref: string
  booking_id: string | null; mode: string; http_status: number; note: string; created_at: string
}
export interface Ledger {
  bookings: Booking[]
  requests: SupplierRequest[]
  summary: Record<string, { requests: number; book_requests: number; bookings: number; active: number }>
}

export interface AuditCheck { id: string; title: string; ok: boolean; detail: string }
export interface AuditCard {
  order_id: string; ok: boolean; status: OrderStatus; checks: AuditCheck[]; covers: string[]; audited_at: string; route: string
}
export interface Autopilot {
  running: boolean; interval_s: number; created: number; only: string | null
  last: { order_id: string; scenario: string; title: string } | null
  counts?: Record<string, number>; scenarios?: { code: string; title: string }[]; last_error?: string | null
}
export interface LiveSummary {
  orders: { total: number; by_status: Record<string, number> }
  audit: { checked: number; passed: number; failed: number; duplicates: number }
  requirements: { key: string; title: string; orders: number }[]
  counters: Record<string, number>
  supplier_requests: number
  recent_audits: AuditCard[]
  autopilot: Autopilot
  live: { clients: number; db: boolean; delivered: number }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function detailToText(detail: unknown): string {
  if (!detail) return ''
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : String(d))).join('; ')
  try { return JSON.stringify(detail) } catch { return String(detail) }
}

function adminHeader(): Record<string, string> {
  const t = localStorage.getItem(ADMIN_KEY)
  return t ? { 'X-Admin-Token': t } : {}
}

/** На публичном стенде сброс и хаос-прогон закрыты токеном: спрашиваем его один раз и запоминаем. */
async function withAdmin<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn()
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 403) throw e
    const t = window.prompt('Это действие закрыто на публичном стенде. Токен администратора:')
    if (!t) throw e
    localStorage.setItem(ADMIN_KEY, t.trim())
    return fn()
  }
}

export interface RawResponse<T> { status: number; data: T }

async function raw<T>(method: string, url: string, body?: unknown, headers: Record<string, string> = {}): Promise<RawResponse<T>> {
  let res: Response
  try {
    res = await fetch(url, {
      method,
      headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...adminHeader(), ...headers },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'Сервер недоступен. Проверьте, что бэкенд запущен.')
  }
  const text = await res.text()
  let data: unknown = null
  if (text) { try { data = JSON.parse(text) } catch { data = text } }
  if (!res.ok) {
    const msg = data && typeof data === 'object' && 'detail' in data ? detailToText((data as { detail: unknown }).detail) : ''
    throw new ApiError(res.status, msg || (res.status >= 502 && res.status <= 504 ? 'Сервер недоступен' : `Ошибка ${res.status}`))
  }
  return { status: res.status, data: data as T }
}

const get = <T>(url: string) => raw<T>('GET', url).then((r) => r.data)
const post = <T>(url: string, body?: unknown) => raw<T>('POST', url, body ?? {}).then((r) => r.data)
const put = <T>(url: string, body?: unknown) => raw<T>('PUT', url, body ?? {}).then((r) => r.data)
const del = <T>(url: string) => raw<T>('DELETE', url).then((r) => r.data)

const qs = (p: Record<string, string | number | undefined | null>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => [k, String(v)])).toString()

export const api = {
  cities: () => get<City[]>('/api/catalog/cities'),
  search: (t: Trip) => get<SearchResult>(`/api/catalog/search?${qs({ from: t.from, to: t.to, date_from: t.date_from, date_to: t.date_to, travelers: t.travelers })}`),

  createOrder: (body: CreateOrderBody, key: string, scenario?: string) =>
    raw<CreateOrderResp>('POST', '/api/orders', body, { 'Idempotency-Key': key, ...(scenario && scenario !== 'happy' ? { 'X-Demo-Scenario': scenario } : {}) }).then((r) => r.data),
  orders: (limit = 30) => get<Order[]>(`/api/orders?${qs({ limit })}`),
  order: (id: string) => get<Order>(`/api/orders/${encodeURIComponent(id)}`),
  orderEvents: (id: string, after = 0) => get<OrderEvent[]>(`/api/orders/${encodeURIComponent(id)}/events?${qs({ after })}`),
  events: (after = 0, limit = 200) => get<OrderEvent[]>(`/api/events?${qs({ after, limit })}`),
  decision: (id: string, accept: boolean) => post<unknown>(`/api/orders/${encodeURIComponent(id)}/decision`, { accept }),
  cancel: (id: string) => post<unknown>(`/api/orders/${encodeURIComponent(id)}/cancel`),

  attention: () => get<Order[]>('/api/ops/attention'),
  retryCancel: (stepId: string | number) => post<unknown>(`/api/ops/steps/${stepId}/retry-cancel`),
  markResolved: (stepId: string | number) => post<unknown>(`/api/ops/steps/${stepId}/mark-resolved`),

  workers: () => get<Worker[]>('/api/system/workers'),
  getCrash: () => get<{ step_type: StepType | null }>('/api/demo/crash'),
  setCrash: (step_type: StepType) => post<unknown>('/api/demo/crash', { step_type }),
  clearCrash: () => del<unknown>('/api/demo/crash'),
  reset: () => withAdmin(() => post<unknown>('/api/demo/reset')),
  stats: () => get<Stats>('/api/stats'),
  startChaosRun: (p: { n: number; probability: number; crash_every_s: number }) => withAdmin(() => post<unknown>('/api/demo/chaos-run', p)),
  scenarios: () => get<{ code: string; title: string }[]>('/api/demo/scenarios'),
  inject: (scenario: string) => post<{ scenario: string; title: string }>('/api/demo/inject', { scenario }),
  chaosRun: () => get<ChaosRun>('/api/demo/chaos-run'),

  liveSummary: () => get<LiveSummary>('/api/live/summary'),
  supplierLog: (limit = 150) => get<SupplierRequest[]>(`/api/live/suppliers?${qs({ limit })}`),
  autopilot: () => get<Autopilot>('/api/demo/autopilot'),
  setAutopilot: (body: { running: boolean; interval_s?: number; only?: string | null }) => post<Autopilot>('/api/demo/autopilot', body),
}

export const sim = {
  meta: () => get<SimMeta>('/sim/meta'),
  chaos: () => get<ChaosRule[]>('/sim/chaos'),
  setRule: (supplier: string, op: string, body: { mode: string; remaining: number | null; probability: number; delay_ms: number }) =>
    put<unknown>(`/api/admin/sim/chaos/${encodeURIComponent(supplier)}/${encodeURIComponent(op)}`, body),
  preset: (code: string) => post<unknown>(`/api/admin/sim/preset/${encodeURIComponent(code)}`),
  ledger: (orderRef?: string) => get<Ledger>(`/sim/ledger${orderRef ? `?${qs({ order_ref: orderRef })}` : ''}`),
}

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return String(e)
}
