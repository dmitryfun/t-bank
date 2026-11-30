<script setup lang="ts">
// A3 · Путешествия. Наша фича «Поездка целиком» встроена первой карточкой раздела.
import { useRouter } from 'vue-router'
import { Briefcase, Plane, Hotel, TrainFront, Luggage } from 'lucide-vue-next'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import TabBar from '../ui/TabBar.vue'
import IconCircle from '../ui/IconCircle.vue'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const sections = [
  { title: 'Авиабилеты', sub: 'Кэшбэк до 7%', icon: Plane },
  { title: 'Отели', sub: 'Кэшбэк до 10%', icon: Hotel },
  { title: 'Поезда', sub: 'Кэшбэк до 5%', icon: TrainFront },
]
const outside = () => toasts.info('Отдельные разделы уже есть в Т-Банке', 'Наша фича — «Поездка целиком»')
</script>

<template>
  <Screen>
    <template #nav>
      <NavBar title="Путешествия" back="/city">
        <template #right>
          <button class="text-[#428BF9] cursor-pointer" aria-label="Мои поездки" @click="router.push('/trips')"><Luggage :size="24" /></button>
        </template>
      </NavBar>
    </template>
    <div class="px-4 pt-4 pb-6 space-y-5">
      <button
        class="w-full text-left rounded-3xl bg-white p-5 border-2 border-[#FFDD2D] shadow-[0_6px_34px_rgba(255,221,45,.35)] flex items-center gap-3 cursor-pointer active:scale-[.99] transition"
        @click="router.push('/trip/new')"
      >
        <div class="flex-1">
          <div class="flex items-center gap-2">
            <span class="text-[20px] font-bold text-[#333]">Поездка целиком</span>
            <span class="rounded-full bg-[#FFDD2D] px-2 h-5 inline-flex items-center text-[12px] font-medium text-[#333]">Новое</span>
          </div>
          <div class="mt-1 text-[14px] leading-4 text-[#9299A2]">Перелёт + отель + трансфер одной оплатой</div>
        </div>
        <IconCircle :icon="Briefcase" bg="#FFDD2D" color="#333" />
      </button>

      <button
        v-for="s in sections" :key="s.title"
        class="w-full text-left rounded-3xl bg-white p-5 h-[81px] shadow-[0_6px_34px_rgba(0,0,0,.12)] flex items-center gap-3 cursor-pointer"
        @click="outside"
      >
        <div class="flex-1">
          <div class="text-[20px] font-bold text-[#333]">{{ s.title }}</div>
          <div class="text-[14px] text-[#9299A2]">{{ s.sub }}</div>
        </div>
        <IconCircle :icon="s.icon" />
      </button>
    </div>
    <template #bottom><TabBar active="city" /></template>
  </Screen>
</template>
