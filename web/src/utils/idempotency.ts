import { hash, stableStringify, uuid } from './format'

const KEY = 't-trips:idem-keys'
const MAX = 60

type Store = Record<string, { key: string; at: number }>

function load(): Store {
  try { return JSON.parse(localStorage.getItem(KEY) || '{}') as Store } catch { return {} }
}

/** Один и тот же состав корзины → один и тот же Idempotency-Key; другой состав → новый ключ. */
export function idempotencyKeyFor(body: unknown): { key: string; hash: string; reused: boolean } {
  const h = hash(stableStringify(body))
  const store = load()
  if (store[h]) return { key: store[h].key, hash: h, reused: true }
  const key = uuid()
  store[h] = { key, at: Date.now() }
  const entries = Object.entries(store).sort((a, b) => b[1].at - a[1].at).slice(0, MAX)
  localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(entries)))
  return { key, hash: h, reused: false }
}

export function peekKey(body: unknown): string | null {
  return load()[hash(stableStringify(body))]?.key ?? null
}
