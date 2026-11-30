<script setup lang="ts">
// A1 · Главная. Вёрстка, цвета и иконки — как в веб-версии Т-Банка (светлая тема).
// Данные подставные. Кликабелен баннер «Поездка целиком».
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Screen from '../ui/Screen.vue'
import TabBar from '../ui/TabBar.vue'
import TbIcon from '../ui/TbIcon.vue'

const router = useRouter()
const banner = ref(true)
const actions = [
  { icon: 'sbp', label: 'Перевести\nпо телефону', glow: true },
  { icon: 'plus', label: 'Пополнить\nсчёт', glow: false },
  { icon: 'transfer', label: 'Между\nсчетами', glow: false },
  { icon: 'qr', label: 'Сканировать\nQR-код', glow: false },
] as const
</script>

<template>
  <Screen>
    <div class="px-4 pt-3 pb-6 stagger">
      <!-- шапка: аватар, имя, подарок -->
      <div class="flex items-center h-12">
        <div class="size-10 rounded-full bg-[#C4C8CD] grid place-items-center text-[17px] font-medium text-white">М</div>
        <div class="ml-2 text-[24px] leading-[28px] font-bold flex items-center gap-1.5">Михаил <TbIcon name="chevron" :w="7" :h="16" class="mt-0.5" /></div>
        <div class="ml-auto size-10 rounded-full grid place-items-center text-white" style="background: linear-gradient(201.68deg, #7D2AFE 8.69%, #8418E4 91.55%)">
          <TbIcon name="gift" :size="22" />
        </div>
      </div>

      <div class="mt-5 h-9 rounded-full bg-[rgba(0,16,36,.06)] flex items-center gap-2 px-2.5 text-[#9299A2] text-[16px]">
        <TbIcon name="search" :size="24" /> Поиск
      </div>

      <div class="mt-5 grid grid-cols-2 gap-[18px]">
        <div class="tap rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-panel)] h-[130px]">
          <div class="text-[16px] leading-[19px] font-bold">Все операции</div>
          <div class="mt-1.5 text-[14px] leading-4">Трат в ноябре<br>24 350 ₽</div>
          <div class="mt-3.5 h-[9px] rounded-full overflow-hidden flex">
            <span class="w-[36%] bg-[#5BC0DE]" /><span class="w-[12%] bg-[#F7866E]" /><span class="w-[14%] bg-[#F59D3D]" /><span class="w-[6%] bg-[#4CAF7A]" /><span class="flex-1 bg-[#A9C4DA]" />
          </div>
        </div>
        <div class="tap rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-panel)] h-[130px]">
          <div class="text-[16px] leading-[19px] font-bold">Кэшбэк<br>и бонусы</div>
          <div class="mt-[14px] flex gap-1.5">
            <img v-for="i in ['t-shop', 'magnit', 'pyaterochka']" :key="i" :src="`/img/${i}.png`" alt="" class="size-9 rounded-[33%] object-cover bg-[rgba(0,16,36,.03)]" />
          </div>
        </div>
      </div>

      <div class="mt-5 grid grid-cols-4 gap-3">
        <div v-for="a in actions" :key="a.label" class="tap flex flex-col items-center cursor-pointer">
          <div class="relative h-12 w-full rounded-2xl bg-[rgba(0,16,36,.03)] grid place-items-center text-[#428BF9] overflow-hidden">
            <span v-if="a.glow" class="absolute inset-0" style="background: radial-gradient(circle at 30% 0%, rgba(255,106,20,.25), transparent 55%), radial-gradient(circle at 30% 100%, rgba(0,219,92,.2), transparent 55%), radial-gradient(circle at 0% 50%, rgba(47,37,212,.25), transparent 55%)" />
            <TbIcon :name="a.icon" :size="24" class="relative" />
          </div>
          <div class="mt-2 text-[11px] leading-[13px] text-center whitespace-pre-line">{{ a.label }}</div>
        </div>
      </div>

      <div class="tap mt-5 rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-card)]">
        <div class="flex items-start gap-4">
          <div class="size-10 rounded-full bg-[#428BF9] grid place-items-center text-white"><TbIcon name="rub" :size="24" /></div>
          <div>
            <div class="text-[16px] leading-[19px] font-bold">12 450 ₽</div>
            <div class="text-[14px] leading-4 mt-0.5">Black</div>
          </div>
          <span class="ml-auto rounded-full bg-[#333] text-white px-2 h-6 inline-flex items-center gap-0.5 text-[11px] font-bold"><TbIcon name="crown" :size="12" /> 196 ₽</span>
        </div>
        <div class="mt-3 ml-14 flex gap-2">
          <span class="h-8 w-12 rounded-[5px] bg-gradient-to-br from-[#3A3F66] to-[#1E2240]" />
          <span class="h-8 w-12 rounded-[5px] bg-gradient-to-br from-[#2B2B2B] to-[#000]" />
        </div>
      </div>

      <Transition name="fold">
        <button
          v-if="banner"
          class="tap hint relative mt-5 w-full text-left rounded-3xl bg-white p-5 pr-28 shadow-[var(--tb-shadow-panel)] cursor-pointer overflow-hidden border-2 border-[#FFDD2D]"
          @click="router.push('/travel')"
        >
          <span class="inline-flex rounded-full bg-[#FFDD2D] px-2 h-5 items-center text-[11px] font-medium mb-1.5">Новое в Путешествиях</span>
          <div class="text-[16px] leading-[19px] font-bold">Поездка целиком —<br>одной оплатой</div>
          <div class="mt-1 text-[14px] leading-4 flex items-center gap-1">Перелёт, отель и трансфер <TbIcon name="chevron" :w="6" :h="12" class="nudge text-[#428BF9]" /></div>
          <img src="/img/travel.png" alt="" class="float absolute right-4 top-1/2 -mt-10 w-20 h-20 object-contain" />
          <span class="absolute right-3 top-3 size-6 rounded-full bg-[rgba(0,16,36,.06)] grid place-items-center text-[#9299A2]" @click.stop="banner = false"><TbIcon name="close" :size="12" /></span>
        </button>
      </Transition>

      <div class="tap mt-5 rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-card)] flex items-center gap-4">
        <div class="size-10 rounded-full bg-[#428BF9] grid place-items-center text-white"><TbIcon name="invest" :size="24" /></div>
        <div>
          <div class="text-[16px] leading-[19px] font-bold">48 300 ₽</div>
          <div class="text-[14px] leading-4 mt-0.5">Инвестиции</div>
        </div>
      </div>
    </div>
    <template #bottom><TabBar active="home" /></template>
  </Screen>
</template>

<style scoped>
.fold-leave-active { transition: all .3s ease; overflow: hidden; }
.fold-leave-to { opacity: 0; transform: scale(.95); max-height: 0; margin-top: 0; padding-top: 0; padding-bottom: 0; }
</style>
