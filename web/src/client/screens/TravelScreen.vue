<script setup lang="ts">
// A3 · Путешествия — карточки разделов как в веб-версии Т-Банка; наша фича «Поездка целиком» первой.
import { useRouter } from 'vue-router'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import TabBar from '../ui/TabBar.vue'
import TbIcon, { type TbIconName } from '../ui/TbIcon.vue'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const sections: { title: string; sub: string; icon: TbIconName }[] = [
  { title: 'Авиабилеты', sub: 'Кэшбэк до 7%', icon: 'plane' },
  { title: 'Отели', sub: 'Кэшбэк до 10%', icon: 'hotel' },
  { title: 'Поезда', sub: 'Кэшбэк до 5%', icon: 'train' },
]
const outside = () => toasts.info('Отдельные разделы уже есть в Т-Банке', 'Наша фича — «Поездка целиком»')
</script>

<template>
  <Screen>
    <template #nav>
      <NavBar title="Путешествия" back="/city">
        <template #right>
          <button class="tap text-[#428BF9] cursor-pointer" aria-label="Мои поездки" @click="router.push('/trips')"><TbIcon name="invest" :size="24" /></button>
        </template>
      </NavBar>
    </template>
    <div class="px-4 pt-4 pb-6 space-y-5 stagger">
      <button
        class="tap hint relative w-full text-left rounded-3xl bg-white p-5 border-2 border-[#FFDD2D] shadow-[var(--tb-shadow-panel)] flex items-center gap-3 cursor-pointer overflow-hidden"
        @click="router.push('/trip/new')"
      >
        <div class="flex-1 relative">
          <div class="flex items-center gap-2">
            <span class="text-[20px] leading-[23px] font-bold">Поездка целиком</span>
            <span class="rounded-full bg-[#FFDD2D] px-2 h-5 inline-flex items-center text-[12px] font-medium">Новое</span>
          </div>
          <div class="mt-1 text-[14px] leading-4 text-[#9299A2]">Перелёт + отель + трансфер<br>одной оплатой</div>
        </div>
        <div class="relative size-10 rounded-full bg-[#FFDD2D] grid place-items-center text-[#333]"><TbIcon name="invest" :size="24" /></div>
      </button>

      <button
        v-for="s in sections" :key="s.title"
        class="tap w-full text-left rounded-3xl bg-white px-5 h-[81px] shadow-[var(--tb-shadow-panel)] flex items-center gap-3 cursor-pointer"
        @click="outside"
      >
        <div class="flex-1">
          <div class="text-[20px] leading-[23px] font-bold">{{ s.title }}</div>
          <div class="mt-1 text-[14px] leading-4 text-[#9299A2]">{{ s.sub }}</div>
        </div>
        <div class="size-10 rounded-full bg-[#428BF9] grid place-items-center text-white"><TbIcon :name="s.icon" :size="24" /></div>
      </button>
    </div>
    <template #bottom><TabBar active="city" /></template>
  </Screen>
</template>
