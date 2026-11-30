import { onBeforeUnmount, onMounted } from 'vue'

/** Периодический вызов fn без наложения запросов; останавливается при размонтировании и когда вкладка скрыта. */
export function usePoll(fn: () => Promise<unknown> | unknown, ms: number, opts: { immediate?: boolean } = {}) {
  let timer: number | undefined
  let busy = false
  let stopped = false

  async function tick() {
    if (stopped || busy || document.hidden) return
    busy = true
    try { await fn() } catch { /* ошибки обрабатывает fn */ } finally { busy = false }
  }
  function start() {
    stopped = false
    if (opts.immediate !== false) tick()
    timer = window.setInterval(tick, ms)
  }
  function stop() {
    stopped = true
    if (timer) clearInterval(timer)
    timer = undefined
  }
  onMounted(start)
  onBeforeUnmount(stop)
  return { tick, stop, start }
}
