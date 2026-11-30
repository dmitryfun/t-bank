<script setup lang="ts">
import { ref } from 'vue'
import { storeToRefs } from 'pinia'
import { Bomb, X } from 'lucide-vue-next'
import { api, type StepType } from '../api'
import { useWorkers } from '../stores/workers'
import { useToasts } from '../stores/toast'
import { STEP_LABELS } from '../utils/format'
import { useAdmin } from '../stores/admin'
import AdminLock from './AdminLock.vue'

const admin = useAdmin()

defineProps<{ dark?: boolean }>()
const toasts = useToasts()
const store = useWorkers()
const { crashStep } = storeToRefs(store)
const choice = ref<StepType>('HOTEL')
const busy = ref(false)
const types: StepType[] = ['FLIGHT', 'HOTEL', 'TRANSFER', 'INSURANCE']

async function arm() {
  busy.value = true
  try {
    await api.setCrash(choice.value)
    crashStep.value = choice.value
    toasts.warning('Бомба заложена', `Воркер упадёт на шаге «${STEP_LABELS[choice.value]}» — после запроса поставщику, до записи ответа`)
    store.refresh()
  } catch (e) { toasts.error('Не удалось заложить сбой', e) } finally { busy.value = false }
}
async function disarm() {
  busy.value = true
  try { await api.clearCrash(); crashStep.value = null; toasts.info('Сбой отменён') }
  catch (e) { toasts.error('Не удалось отменить сбой', e) } finally { busy.value = false }
}
</script>

<template>
  <AdminLock v-if="!admin.admin" :dark="dark" text="«Уронить воркер» — после входа" />
  <div v-else class="flex flex-wrap items-center gap-2">
    <select
      v-model="choice"
      class="h-9 rounded-xl px-3 text-sm font-medium outline-none cursor-pointer"
      :class="dark ? 'bg-white/5 border border-white/10 text-zinc-100' : 'bg-bg border border-line text-ink'"
    >
      <option v-for="t in types" :key="t" :value="t" class="text-ink">{{ STEP_LABELS[t] }}</option>
    </select>
    <button
      class="btn btn-sm"
      :class="dark ? 'bg-red-500/90 hover:bg-red-500 text-white' : 'bg-red-500 hover:bg-red-600 text-white'"
      :disabled="busy" @click="arm"
    >
      <Bomb :size="16" /> Уронить оркестратор на шаге
    </button>
    <span
      v-if="crashStep"
      class="inline-flex items-center gap-1.5 rounded-full h-7 pl-3 pr-1 text-xs font-semibold bg-red-500/15 text-red-400 border border-red-500/30 animate-pulse"
    >
      заряжено: {{ STEP_LABELS[crashStep] ?? crashStep }}
      <button class="size-5 grid place-items-center rounded-full hover:bg-red-500/20 cursor-pointer" title="Снять" @click="disarm"><X :size="12" /></button>
    </span>
  </div>
</template>
