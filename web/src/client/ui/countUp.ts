import { ref, watch, type Ref } from 'vue'

/** Плавно «докручивает» число к новому значению (суммы в корзине и на итоговых экранах). */
export function useCountUp(src: Ref<number | null | undefined>, ms = 700) {
  const shown = ref(0)
  let raf = 0
  watch(src, (to) => {
    cancelAnimationFrame(raf)
    const from = shown.value, target = Number(to ?? 0), t0 = performance.now()
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / ms)
      shown.value = Math.round(from + (target - from) * (1 - (1 - k) ** 3))
      if (k < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }, { immediate: true })
  return shown
}
