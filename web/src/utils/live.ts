import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { OrderEvent, SupplierRequest } from '../api'

export type LiveMessage =
  | { kind: 'hello'; order: string | null; db: boolean }
  | { kind: 'ping' }
  | { kind: 'event'; order_id: string | null; data: OrderEvent }
  | { kind: 'supplier'; order_id: string | null; data: SupplierRequest }

interface LiveOptions {
  /** id заказа: только его события. Без него — весь поток системы. */
  order?: () => string | undefined
  onEvent?: (e: OrderEvent) => void
  onSupplier?: (r: SupplierRequest) => void
  /** Вызывается при каждом (пере)подключении: досинхронизироваться по REST за время обрыва. */
  onOpen?: () => void
}

/**
 * Живой канал WebSocket (/api/ws). Сервер пушит каждое событие сразу после коммита в БД
 * (PostgreSQL LISTEN/NOTIFY → API → браузер). При обрыве переподключаемся с паузой 0,5…5 с.
 */
export function useLive(opts: LiveOptions) {
  const connected = ref(false)
  const received = ref(0)
  let ws: WebSocket | null = null
  let retry = 0
  let timer: number | undefined
  let closed = false

  function url() {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const order = opts.order?.()
    return `${proto}://${location.host}/api/ws${order ? `?order=${encodeURIComponent(order)}` : ''}`
  }

  function connect() {
    if (closed) return
    try {
      ws = new WebSocket(url())
    } catch {
      schedule()
      return
    }
    ws.onopen = () => {
      connected.value = true
      retry = 0
      opts.onOpen?.()
    }
    ws.onmessage = (m) => {
      let msg: LiveMessage
      try { msg = JSON.parse(m.data) } catch { return }
      if (msg.kind === 'event') { received.value++; opts.onEvent?.(msg.data) }
      else if (msg.kind === 'supplier') { received.value++; opts.onSupplier?.(msg.data) }
    }
    ws.onclose = () => {
      connected.value = false
      ws = null
      schedule()
    }
    ws.onerror = () => ws?.close()
  }

  function schedule() {
    if (closed) return
    const delay = Math.min(5000, 500 * 2 ** retry++)
    timer = window.setTimeout(connect, delay)
  }

  /** Переподключиться (например, сменился заказ). */
  function restart() {
    if (timer) clearTimeout(timer)
    retry = 0
    if (ws) { ws.onclose = null; ws.close(); ws = null }
    connected.value = false
    connect()
  }

  onMounted(connect)
  onBeforeUnmount(() => {
    closed = true
    if (timer) clearTimeout(timer)
    if (ws) { ws.onclose = null; ws.close() }
  })
  return { connected, received, restart }
}

/** Вызвать fn не чаще, чем раз в ms (последний вызов не теряется). */
export function throttle(fn: () => void, ms: number) {
  let t: number | undefined
  let pending = false
  return () => {
    if (t) { pending = true; return }
    fn()
    t = window.setTimeout(() => {
      t = undefined
      if (pending) { pending = false; fn() }
    }, ms)
  }
}
