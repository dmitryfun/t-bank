<script setup lang="ts">
import { useAdmin } from '../stores/admin'
import AdminLock from '../components/AdminLock.vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { FlaskConical, Zap, RotateCcw, LoaderCircle, Bomb, Check, ScrollText } from 'lucide-vue-next'
import { api, sim, type ChaosRule, type OrderEvent, type SimMeta } from '../api'
import { useToasts } from '../stores/toast'
import { usePoll } from '../utils/poll'
import SupplierIcon from '../components/SupplierIcon.vue'
import WorkerIndicator from '../components/WorkerIndicator.vue'
import CrashButton from '../components/CrashButton.vue'
import EventLog from '../components/EventLog.vue'

const toasts = useToasts()
const meta = ref<SimMeta | null>(null)
const lastPreset = ref<string | null>(localStorage.getItem('t-trips:last-preset'))
const busyPreset = ref<string | null>(null)
const admin = useAdmin()
const loadError = ref(false)

interface Cell { mode: string; remaining: string; probability: number; delay_ms: number; dirty: boolean; saving: boolean; saved: boolean }
const cells = reactive<Record<string, Cell>>({})
const DEFAULT_OPS = ['book', 'cancel', 'action', 'alternatives']
const opLabels: Record<string, string> = { book: 'Бронь', cancel: 'Отмена', action: 'Действие', alternatives: 'Замены', status: 'Статус' }
const ops = computed(() => {
  const m = meta.value?.ops?.filter((o) => DEFAULT_OPS.includes(o)) ?? []
  return m.length ? DEFAULT_OPS.filter((o) => m.includes(o)) : DEFAULT_OPS
})
const defaultMode = computed(() => meta.value?.modes?.[0]?.code ?? 'OK')
const k = (s: string, o: string) => `${s}/${o}`

function ensure(s: string, o: string): Cell {
  const key = k(s, o)
  if (!cells[key]) cells[key] = { mode: defaultMode.value, remaining: '', probability: 1, delay_ms: 0, dirty: false, saving: false, saved: false }
  return cells[key]
}

async function loadRules() {
  try {
    const rules: ChaosRule[] = await sim.chaos()
    for (const r of rules ?? []) {
      const c = ensure(r.supplier, r.op)
      if (c.dirty || c.saving) continue
      c.mode = r.mode
      c.remaining = r.remaining === null || r.remaining === undefined ? '' : String(r.remaining)
      c.probability = r.probability ?? 1
      c.delay_ms = r.delay_ms ?? 0
    }
    loadError.value = false
  } catch { loadError.value = true }
}

onMounted(async () => {
  try {
    meta.value = await sim.meta()
    for (const s of meta.value.suppliers) for (const o of ops.value) ensure(s.code, o)
  } catch (e) {
    loadError.value = true
    toasts.error('Имитатор поставщиков недоступен', e)
  }
})
usePoll(loadRules, 2500)

async function save(s: string, o: string) {
  const c = ensure(s, o)
  c.saving = true
  const remaining = c.remaining.trim() === '' ? null : Math.max(0, parseInt(c.remaining, 10) || 0)
  const probability = Math.min(1, Math.max(0, Number(c.probability) || 0))
  try {
    await sim.setRule(s, o, { mode: c.mode, remaining, probability, delay_ms: Math.max(0, Number(c.delay_ms) || 0) })
    c.dirty = false
    c.saved = true
    setTimeout(() => (c.saved = false), 900)
    lastPreset.value = null
  } catch (e) { toasts.error('Не удалось применить правило', e) } finally { c.saving = false }
}
function touch(s: string, o: string) { ensure(s, o).dirty = true }

async function applyPreset(code: string, title: string) {
  busyPreset.value = code
  try {
    await sim.preset(code)
    lastPreset.value = code
    localStorage.setItem('t-trips:last-preset', code)
    for (const c of Object.values(cells)) c.dirty = false
    await loadRules()
    toasts.success(`Пресет «${title}» применён`)
  } catch (e) { toasts.error('Не удалось применить пресет', e) } finally { busyPreset.value = null }
}

const resetting = ref(false)
async function resetDemo() {
  if (!confirm('Сбросить демо? Все заказы, события и брони у поставщиков будут удалены.')) return
  resetting.value = true
  try {
    await api.reset()
    lastPreset.value = null
    localStorage.removeItem('t-trips:last-preset')
    localStorage.removeItem('t-trips:idem-keys')
    events.value = []; lastId = 0
    await loadRules()
    toasts.success('Демо сброшено', 'Чистая база, поставщики в нормальном режиме')
  } catch (e) { toasts.error('Сброс не удался', e) } finally { resetting.value = false }
}

// глобальный журнал
const events = ref<OrderEvent[]>([])
let lastId = 0
usePoll(async () => {
  try {
    const fresh = await api.events(lastId, 200)
    if (fresh?.length) {
      events.value = [...events.value, ...fresh].slice(-300)
      lastId = Math.max(lastId, ...fresh.map((e) => e.id))
    }
  } catch { /* молча */ }
}, 1500)
</script>

<template>
  <div class="max-w-[1440px] mx-auto px-4 lg:px-6 py-6 space-y-6">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-3xl font-extrabold tracking-tight flex items-center gap-3"><FlaskConical :size="28" /> Панель хаоса</h1>
        <p class="text-muted mt-1">Инструмент QA: ломаем поставщиков и оркестратор, смотрим, как сага выживает.</p>
      </div>
      <AdminLock v-if="!admin.admin" text="Менять сбои и сбрасывать — после входа" />
      <button v-else class="btn btn-ghost !bg-white border border-line" :disabled="resetting" @click="resetDemo">
        <LoaderCircle v-if="resetting" :size="16" class="animate-spin" /><RotateCcw v-else :size="16" /> Сбросить демо
      </button>
    </div>

    <fieldset :disabled="!admin.admin" class="min-w-0 space-y-6" :class="!admin.admin && 'opacity-70'">
    <!-- Presets -->
    <section>
      <h2 class="text-sm font-semibold uppercase tracking-wider text-muted mb-2">Сценарии в одну кнопку</h2>
      <div class="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
        <button
          v-for="p in meta?.presets ?? []" :key="p.code"
          class="card p-4 text-left border-2 transition cursor-pointer hover:shadow-[var(--shadow-lift)] relative"
          :class="lastPreset === p.code ? 'border-ink !bg-ty' : 'border-transparent'"
          :disabled="!!busyPreset" @click="applyPreset(p.code, p.title)"
        >
          <div class="flex items-center gap-2 font-semibold">
            <LoaderCircle v-if="busyPreset === p.code" :size="16" class="animate-spin" />
            <Check v-else-if="lastPreset === p.code" :size="16" :stroke-width="3" />
            <Zap v-else :size="16" class="text-ty-dark" />
            {{ p.title }}
          </div>
          <div class="text-xs mt-1" :class="lastPreset === p.code ? 'text-ink/70' : 'text-muted'">{{ p.desc }}</div>
        </button>
        <div v-if="!meta" class="text-muted text-sm">{{ loadError ? 'Имитатор недоступен (/sim/meta)' : 'Загрузка…' }}</div>
      </div>
    </section>

    <!-- Crash -->
    <section class="dark-panel p-5 flex flex-wrap items-start justify-between gap-4">
      <div>
        <div class="flex items-center gap-2 font-bold"><Bomb :size="18" class="text-red-400" /> Уронить оркестратор</div>
        <p class="text-sm text-zinc-400 mt-1 max-w-lg">Воркер завершится сразу после отправки запроса поставщику, до записи ответа. Другой воркер (или перезапущенный) подхватит шаг по истёкшей аренде и проверит статус у поставщика.</p>
        <div class="mt-3"><WorkerIndicator dark detailed /></div>
      </div>
      <CrashButton dark />
    </section>

    <!-- Grid -->
    <section class="card p-4 sm:p-5">
      <div class="flex items-center justify-between gap-2 mb-3 flex-wrap">
        <h2 class="text-lg font-bold">Режимы поставщиков</h2>
        <div class="text-xs text-muted">«осталось раз» пусто — всегда · вероятность 0–1 · задержка в мс · Enter/уход с поля — применить</div>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full min-w-[960px] text-sm">
          <thead>
            <tr class="text-left text-muted text-xs">
              <th class="py-2 pr-3 font-medium w-44">Поставщик</th>
              <th v-for="o in ops" :key="o" class="py-2 px-2 font-medium">{{ opLabels[o] ?? o }} <span class="font-mono opacity-60">{{ o }}</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in meta?.suppliers ?? []" :key="s.code" class="border-t border-line align-top">
              <td class="py-3 pr-3">
                <div class="flex items-center gap-2 font-semibold"><span class="grid place-items-center size-8 rounded-xl bg-bg"><SupplierIcon :code="s.code" :size="16" /></span>{{ s.name }}</div>
                <div class="text-[11px] text-muted font-mono mt-0.5 ml-10">{{ s.code }}</div>
              </td>
              <td v-for="o in ops" :key="o" class="py-3 px-2">
                <div
                  class="rounded-2xl p-2 space-y-1.5 transition border"
                  :class="[ensure(s.code, o).mode !== defaultMode ? 'bg-ty-soft border-ty' : 'bg-bg border-transparent', ensure(s.code, o).saved ? 'ring-2 ring-emerald-400' : '']"
                >
                  <select v-model="ensure(s.code, o).mode" class="w-full h-8 rounded-lg bg-white px-2 text-xs font-semibold outline-none cursor-pointer border border-line" @change="save(s.code, o)">
                    <option v-for="m in meta?.modes ?? []" :key="m.code" :value="m.code">{{ m.name }}</option>
                  </select>
                  <div class="grid grid-cols-3 gap-1">
                    <label class="text-[10px] text-muted">раз
                      <input v-model="ensure(s.code, o).remaining" placeholder="∞" class="w-full h-7 rounded-md bg-white px-1.5 text-xs text-ink border border-line outline-none tnum" @input="touch(s.code, o)" @change="save(s.code, o)" @keyup.enter="save(s.code, o)" />
                    </label>
                    <label class="text-[10px] text-muted">вер.
                      <input v-model.number="ensure(s.code, o).probability" type="number" step="0.1" min="0" max="1" class="w-full h-7 rounded-md bg-white px-1.5 text-xs text-ink border border-line outline-none tnum" @input="touch(s.code, o)" @change="save(s.code, o)" />
                    </label>
                    <label class="text-[10px] text-muted">мс
                      <input v-model.number="ensure(s.code, o).delay_ms" type="number" step="100" min="0" class="w-full h-7 rounded-md bg-white px-1.5 text-xs text-ink border border-line outline-none tnum" @input="touch(s.code, o)" @change="save(s.code, o)" />
                    </label>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dark-panel p-5">
      <div class="flex items-center gap-2 text-sm font-bold mb-2"><ScrollText :size="16" class="text-ty" /> Глобальный журнал</div>
      <div class="rounded-2xl bg-black/40 border border-white/5 p-1.5">
        <EventLog :events="events" height="300px" show-order />
      </div>
    </section>
    </fieldset>
  </div>
</template>
