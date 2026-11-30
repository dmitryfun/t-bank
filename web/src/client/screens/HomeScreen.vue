<script setup lang="ts">
// A1 · Главная. Статичная копия главной Т-Банка; кликабелен баннер «Поездка целиком».
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Search, Gift, Smartphone, Plus, ArrowLeftRight, QrCode, ChevronRight, RussianRuble, TrendingUp, X } from 'lucide-vue-next'
import Screen from '../ui/Screen.vue'
import TabBar from '../ui/TabBar.vue'
import IconCircle from '../ui/IconCircle.vue'

const router = useRouter()
const banner = ref(true)
const actions = [
  { icon: Smartphone, label: 'Перевести\nпо телефону' },
  { icon: Plus, label: 'Пополнить\nсчёт' },
  { icon: ArrowLeftRight, label: 'Между\nсчетами' },
  { icon: QrCode, label: 'Сканировать\nQR-код' },
]
</script>

<template>
  <Screen bg="#F6F7F8">
    <div class="px-4 pt-2 pb-6">
      <div class="flex items-center gap-3 h-11">
        <div class="size-10 rounded-full bg-[#E1E3E4] grid place-items-center text-[17px] font-semibold text-[#333]">М</div>
        <div class="text-[24px] font-bold text-[#333] flex items-center">Михаил <ChevronRight :size="22" class="text-[#333]" /></div>
        <div class="ml-auto size-10 rounded-full bg-[#8C5CF5] grid place-items-center text-white"><Gift :size="20" /></div>
      </div>

      <div class="mt-4 h-9 rounded-full bg-[#00102408] flex items-center gap-2 px-3 text-[#9299A2] text-[15px]">
        <Search :size="18" /> Поиск
      </div>

      <div class="mt-4 grid grid-cols-2 gap-3">
        <div class="rounded-3xl bg-white p-4 shadow-[0_5px_20px_rgba(0,0,0,.06)] h-[130px]">
          <div class="text-[16px] font-bold text-[#333]">Все операции</div>
          <div class="mt-1 text-[13px] leading-4 text-[#333]">Трат в ноябре<br>24 350 ₽</div>
          <div class="mt-3 h-2 rounded-full overflow-hidden flex">
            <span class="w-[30%] bg-[#33C7E8]" /><span class="w-[18%] bg-[#00B92D]" /><span class="w-[14%] bg-[#FF8A1F]" /><span class="w-[10%] bg-[#F52222]" /><span class="flex-1 bg-[#B8BDC4]" />
          </div>
        </div>
        <div class="rounded-3xl bg-white p-4 shadow-[0_5px_20px_rgba(0,0,0,.06)] h-[130px]">
          <div class="text-[16px] leading-[19px] font-bold text-[#333]">Кэшбэк<br>и бонусы</div>
          <div class="mt-4 flex gap-2"><span class="size-9 rounded-[10px] bg-[#2F6BFF]" /><span class="size-9 rounded-[10px] bg-[#3B2A7A]" /><span class="size-9 rounded-[10px] bg-[#2F6BFF]" /></div>
        </div>
      </div>

      <div class="mt-4 grid grid-cols-4 gap-2">
        <div v-for="a in actions" :key="a.label" class="flex flex-col items-center">
          <div class="h-12 w-full rounded-2xl bg-white grid place-items-center text-[#428BF9] shadow-[0_2px_8px_rgba(0,0,0,.04)]"><component :is="a.icon" :size="22" /></div>
          <div class="mt-1.5 text-[11px] leading-[13px] text-center text-[#333] whitespace-pre-line">{{ a.label }}</div>
        </div>
      </div>

      <div class="mt-4 rounded-3xl bg-white p-5 shadow-[0_5px_20px_rgba(0,0,0,.06)]">
        <div class="flex items-start gap-3">
          <IconCircle :icon="RussianRuble" />
          <div>
            <div class="text-[16px] font-bold text-[#333]">12 450 ₽</div>
            <div class="text-[14px] text-[#333]">Black</div>
          </div>
          <span class="ml-auto rounded-full bg-[#00102408] px-2 h-6 inline-flex items-center text-[11px] font-bold text-[#333]">♛ 196 ₽</span>
        </div>
        <div class="mt-3 ml-[52px] flex gap-2"><span class="h-8 w-14 rounded-md bg-[#3A3F66]" /><span class="h-8 w-14 rounded-md bg-[#111]" /></div>
      </div>

      <button
        v-if="banner"
        class="relative mt-4 w-full text-left rounded-3xl bg-white p-5 pr-28 shadow-[0_5px_20px_rgba(0,0,0,.06)] cursor-pointer active:scale-[.99] transition overflow-hidden ring-2 ring-[#FFDD2D]/0 hover:ring-[#FFDD2D]"
        @click="router.push('/travel')"
      >
        <div class="text-[16px] leading-[19px] font-bold text-[#333]">Поездка целиком —<br>одной оплатой</div>
        <div class="mt-1 text-[14px] text-[#333]">Перелёт, отель и трансфер</div>
        <img src="/img/travel_tile_avia_plane.png" alt="" class="absolute right-3 top-1/2 -translate-y-1/2 w-24 h-24 object-contain" />
        <span class="absolute right-3 top-3 size-6 rounded-full bg-[#00102414] grid place-items-center text-white" @click.stop="banner = false"><X :size="14" /></span>
      </button>

      <div class="mt-4 rounded-3xl bg-white p-5 shadow-[0_5px_20px_rgba(0,0,0,.06)] flex items-center gap-3">
        <IconCircle :icon="TrendingUp" />
        <div>
          <div class="text-[16px] font-bold text-[#333]">48 300 ₽</div>
          <div class="text-[14px] text-[#333]">Инвестиции</div>
        </div>
      </div>
    </div>
    <template #bottom><TabBar active="home" /></template>
  </Screen>
</template>
