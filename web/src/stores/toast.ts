import { defineStore } from 'pinia'
import { ref } from 'vue'
import { errText } from '../api'

export type ToastKind = 'info' | 'success' | 'error' | 'warning'
export interface Toast { id: number; kind: ToastKind; title: string; text?: string }

let seq = 1

export const useToasts = defineStore('toasts', () => {
  const items = ref<Toast[]>([])
  const recent = new Map<string, number>()

  function push(kind: ToastKind, title: string, text?: string, ms = 4500) {
    // гасим одинаковые тосты (например, при polling без бэкенда)
    const sig = `${kind}|${title}|${text ?? ''}`
    const now = Date.now()
    if ((recent.get(sig) ?? 0) > now - 6000) return
    recent.set(sig, now)
    const id = seq++
    items.value.push({ id, kind, title, text })
    if (items.value.length > 5) items.value.shift()
    setTimeout(() => dismiss(id), ms)
  }
  function dismiss(id: number) {
    items.value = items.value.filter((t) => t.id !== id)
  }
  const success = (t: string, x?: string) => push('success', t, x)
  const info = (t: string, x?: string) => push('info', t, x)
  const warning = (t: string, x?: string) => push('warning', t, x)
  const error = (t: string, e?: unknown) => push('error', t, e === undefined ? undefined : typeof e === 'string' ? e : errText(e), 6000)

  return { items, push, dismiss, success, info, warning, error }
})
