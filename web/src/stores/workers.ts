import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, type StepType, type Worker } from '../api'

/** Общий стор воркеров оркестратора и «бомбы» (crash на шаге). Опрашивается, пока есть подписчики. */
export const useWorkers = defineStore('workers', () => {
  const workers = ref<Worker[]>([])
  const crashStep = ref<StepType | null>(null)
  const reachable = ref<boolean | null>(null)
  let timer: number | undefined
  let subscribers = 0

  const alive = computed(() => workers.value.filter((w) => w.alive))
  const online = computed(() => alive.value.length > 0)

  async function refresh() {
    try {
      const [w, c] = await Promise.all([api.workers(), api.getCrash().catch(() => ({ step_type: crashStep.value }))])
      workers.value = Array.isArray(w) ? w : []
      crashStep.value = c?.step_type ?? null
      reachable.value = true
    } catch {
      reachable.value = false
      workers.value = []
    }
  }

  function subscribe() {
    subscribers++
    if (subscribers === 1) {
      refresh()
      timer = window.setInterval(refresh, 1500)
    }
    return () => {
      subscribers = Math.max(0, subscribers - 1)
      if (subscribers === 0 && timer) { clearInterval(timer); timer = undefined }
    }
  }

  return { workers, crashStep, reachable, alive, online, refresh, subscribe }
})
