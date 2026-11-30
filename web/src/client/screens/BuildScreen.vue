<script setup lang="ts">
// F1 · Сборка поездки: маршрут, даты, путешественники и что включить. «Собрать поездку» ищет у партнёров.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowUpDown, Car, ShieldCheck, Minus, Plus } from 'lucide-vue-next'
import TbSpinner from '../ui/TbSpinner.vue'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import Toggle from '../ui/Toggle.vue'
import Sheet from '../ui/Sheet.vue'
import IconCircle from '../ui/IconCircle.vue'
import { dateRange, travelersLabel, useDraft } from '../draft'
import { nightsBetween, plural } from '../../utils/format'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const store = useDraft()
const d = store.d
const loading = ref(false)
const datesOpen = ref(false)
const whoOpen = ref(false)
const always = ref(true)
const spins = ref(0)

onMounted(() => store.loadCities())

const nights = computed(() => nightsBetween(d.date_from, d.date_to))
function swap() { [d.from, d.to] = [d.to, d.from]; store.save() }

async function build() {
  if (d.from === d.to) return toasts.warning('Города совпадают', 'Выберите разные города')
  if (nights.value < 1) return toasts.warning('Проверьте даты', 'Дата обратно должна быть позже даты туда')
  loading.value = true
  try {
    // как в приложении Т-Банка: короткий фирменный лоадер, даже если партнёры ответили мгновенно
    await Promise.all([store.search(), new Promise((r) => setTimeout(r, 900))])
    router.push('/trip/cart')
  } catch (e) {
    toasts.error('Не удалось найти варианты', e)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Screen>
    <template #nav><NavBar back="/travel" /></template>
    <div class="px-4 pt-1 pb-6 stagger">
      <div>
        <h1 class="text-[28px] font-bold text-[#333] leading-8">Поездка целиком</h1>
        <span class="mt-2 inline-flex items-center rounded-full bg-[#FFDD2D] px-2 h-6 text-[13px] font-medium text-[#333]">Кэшбэк до 7%</span>
      </div>

      <div class="mt-5 grid grid-cols-[1fr_auto_1fr] gap-2 items-center">
        <label class="relative h-[55px] rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2 cursor-pointer">
          <div class="text-[12px] text-[#9299A2]">Откуда</div>
          <div class="text-[17px] text-[#333] truncate">{{ store.cityName(d.from) }}</div>
          <select v-model="d.from" class="absolute inset-0 opacity-0 cursor-pointer" @change="store.save()">
            <option v-for="c in store.cities" :key="c.code" :value="c.code">{{ c.name }}</option>
          </select>
        </label>
        <button class="size-10 grid place-items-center text-[#428BF9] cursor-pointer transition-transform duration-500" :style="{ transform: `rotate(${spins * 180}deg)` }" aria-label="Поменять местами" @click="spins++; swap()"><ArrowUpDown :size="22" class="rotate-90" /></button>
        <label class="relative h-[55px] rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2 cursor-pointer">
          <div class="text-[12px] text-[#9299A2]">Куда</div>
          <div class="text-[17px] text-[#333] truncate">{{ store.cityName(d.to) }}</div>
          <select v-model="d.to" class="absolute inset-0 opacity-0 cursor-pointer" @change="store.save()">
            <option v-for="c in store.cities" :key="c.code" :value="c.code">{{ c.name }}</option>
          </select>
        </label>
      </div>
      <div class="mt-2 grid grid-cols-2 gap-2">
        <button class="h-[55px] rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2 text-left cursor-pointer" @click="datesOpen = true">
          <div class="text-[12px] text-[#9299A2]">Когда</div>
          <div class="text-[17px] text-[#333] truncate">{{ dateRange(d.date_from, d.date_to) }}</div>
        </button>
        <button class="h-[55px] rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2 text-left cursor-pointer" @click="whoOpen = true">
          <div class="text-[12px] text-[#9299A2]">Кто едет</div>
          <div class="text-[17px] text-[#333]">{{ travelersLabel(d.travelers) }}</div>
        </button>
      </div>

      <div class="mt-5 rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-panel)]">
        <div class="text-[20px] font-bold text-[#333]">Что включить</div>
        <div class="mt-4 space-y-4">
          <div class="flex items-center gap-3">
            <IconCircle tb="plane" />
            <div class="flex-1"><div class="text-[16px] text-[#333]">Перелёт</div><div class="text-[13px] text-[#9299A2]">Туда и обратно</div></div>
            <Toggle v-model="always" disabled />
          </div>
          <div class="flex items-center gap-3">
            <IconCircle tb="hotel" />
            <div class="flex-1"><div class="text-[16px] text-[#333]">Отель</div><div class="text-[13px] text-[#9299A2]">{{ nights }} {{ plural(nights, 'ночь', 'ночи', 'ночей') }}</div></div>
            <Toggle v-model="always" disabled />
          </div>
          <div class="flex items-center gap-3">
            <IconCircle :icon="Car" />
            <div class="flex-1"><div class="text-[16px] text-[#333]">Трансфер</div><div class="text-[13px] text-[#9299A2]">Аэропорт ⇄ отель</div></div>
            <Toggle v-model="d.withTransfer" @update:model-value="store.save()" />
          </div>
          <div class="flex items-center gap-3">
            <IconCircle :icon="ShieldCheck" />
            <div class="flex-1"><div class="text-[16px] text-[#333]">Страховка</div><div class="text-[13px] text-[#9299A2]">Медпомощь до 1 млн ₽</div></div>
            <Toggle v-model="d.withInsurance" @update:model-value="store.save()" />
          </div>
        </div>
      </div>
    </div>
    <template #bottom>
      <div class="px-4 pt-2 pb-4 bg-white">
        <button class="tap w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] flex items-center justify-center gap-2 cursor-pointer active:bg-[#FFCD33] disabled:opacity-60" :disabled="loading" @click="build">
          Собрать поездку
        </button>
      </div>
    </template>

    <Transition name="veil">
      <div v-if="loading" class="absolute inset-0 z-50 bg-white flex flex-col items-center justify-center gap-4">
        <TbSpinner :size="44" />
        <div class="text-[15px] text-[#9299A2]">Ищем варианты у партнёров…</div>
      </div>
    </Transition>

    <Sheet v-model="datesOpen">
      <div class="text-[20px] font-bold text-[#333]">Даты поездки</div>
      <div class="mt-4 grid grid-cols-2 gap-2">
        <label class="rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2"><div class="text-[12px] text-[#9299A2]">Туда</div><input v-model="d.date_from" type="date" class="w-full bg-transparent text-[16px] text-[#333] outline-none" @change="store.save()" /></label>
        <label class="rounded-2xl bg-[rgba(0,16,36,.03)] px-4 py-2"><div class="text-[12px] text-[#9299A2]">Обратно</div><input v-model="d.date_to" type="date" class="w-full bg-transparent text-[16px] text-[#333] outline-none" @change="store.save()" /></label>
      </div>
      <button class="mt-4 w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer" @click="datesOpen = false">Готово</button>
    </Sheet>

    <Sheet v-model="whoOpen">
      <div class="text-[20px] font-bold text-[#333]">Кто едет</div>
      <div class="mt-4 flex items-center justify-between rounded-2xl bg-[rgba(0,16,36,.03)] px-4 h-16">
        <div class="text-[17px] text-[#333]">Взрослые</div>
        <div class="flex items-center gap-4">
          <button class="size-9 rounded-full bg-white grid place-items-center text-[#428BF9] cursor-pointer disabled:opacity-40" :disabled="d.travelers <= 1" @click="d.travelers--; store.save()"><Minus :size="18" /></button>
          <span class="w-4 text-center text-[17px] font-medium tnum">{{ d.travelers }}</span>
          <button class="size-9 rounded-full bg-white grid place-items-center text-[#428BF9] cursor-pointer disabled:opacity-40" :disabled="d.travelers >= 4" @click="d.travelers++; store.save()"><Plus :size="18" /></button>
        </div>
      </div>
      <button class="mt-4 w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer" @click="whoOpen = false">Готово</button>
    </Sheet>
  </Screen>
</template>

<style scoped>
.veil-enter-active, .veil-leave-active { transition: opacity .25s; }
.veil-enter-from, .veil-leave-to { opacity: 0; }
</style>
