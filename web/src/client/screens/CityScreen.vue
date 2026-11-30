<script setup lang="ts">
// A2 · Город — как в веб-версии Т-Банка: пастельные плитки, картинки с CDN Т-Банка, синяя кнопка «Заказы».
// Дальше ведёт только «Путешествия» (подсвечено).
import { useRouter } from 'vue-router'
import Screen from '../ui/Screen.vue'
import TabBar from '../ui/TabBar.vue'
import TbIcon from '../ui/TbIcon.vue'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const outside = () => toasts.info('Этот раздел вне прототипа', 'Нажмите «Путешествия»')
const services = [
  { img: '/img/afisha.png', label: 'Афиша', bg: 'rgba(212,93,140,.1)' },
  { img: '/img/travel.png', label: 'Путешествия', bg: '#EEF9FC', to: '/travel' },
  { img: '/img/prizograd.png', label: 'Призоград', bg: 'rgba(194,119,248,.1)' },
  { img: '/img/5bukv_orange.png', label: '5 букв', bg: 'rgba(255,170,0,.1)' },
  { img: '/img/buyAuto.png', label: 'Купить авто', bg: 'rgba(89,102,149,.1)' },
  { img: '/img/t-shop.png', label: 'T-Shop', bg: 'rgba(144,173,191,.1)' },
  { img: '/img/carwashes_new.png', label: 'Автомойки', bg: 'rgba(124,174,255,.1)' },
  { img: '/img/allServices.png', label: 'Все сервисы', bg: 'rgba(0,16,36,.03)' },
]
</script>

<template>
  <Screen>
    <div class="pt-2 pb-6 stagger">
      <div class="px-4 flex items-center h-14">
        <div class="text-[30px] leading-[33px] font-bold flex items-center gap-1.5">Москва <TbIcon name="chevronDown" :size="16" /></div>
        <span class="ml-auto inline-flex items-center gap-1 rounded-full bg-[#428BF9] text-white h-[30px] pl-2 pr-3 text-[13px] leading-[15px] font-medium"><TbIcon name="orders" :size="18" /> Заказы</span>
      </div>

      <div class="px-4 mt-3 grid grid-cols-2 gap-3">
        <button class="tap relative row-span-2 h-[172px] rounded-2xl overflow-hidden text-left cursor-pointer flex flex-col justify-start" style="background: rgba(124,174,255,.1)" @click="outside">
          <img src="/img/fuel-l-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <div class="relative pt-2.5 pl-3 text-[14px] leading-[15px] font-medium">Топливо</div>
          <span class="absolute left-3 bottom-3 rounded-full bg-[#FFDD2D] px-1.5 h-6 inline-flex items-center gap-0.5 text-[13px] leading-[15px] font-medium"><TbIcon name="crown" :size="14" /> до 6%</span>
        </button>
        <button class="tap relative h-20 rounded-2xl overflow-hidden text-left cursor-pointer flex flex-col justify-start" style="background: rgba(88,192,130,.1)" @click="outside">
          <img src="/img/grocery-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <div class="relative pt-2.5 pl-3 text-[14px] leading-[15px] font-medium">Супермаркеты</div>
          <span class="absolute left-3 bottom-2.5 rounded-full bg-[#FFDD2D] px-1.5 h-[22px] inline-flex items-center gap-0.5 text-[13px] font-medium"><TbIcon name="crown" :size="13" /> 1%</span>
        </button>
        <button class="tap relative h-20 rounded-2xl overflow-hidden text-left cursor-pointer flex flex-col justify-start" style="background: rgba(163,129,255,.1)" @click="outside">
          <img src="/img/shopping-s-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <div class="relative pt-2.5 pl-3 text-[14px] leading-[15px] font-medium">Шопинг</div>
          <span class="absolute left-3 bottom-2.5 rounded-full bg-[#FFDD2D] px-1.5 h-[22px] inline-flex items-center gap-0.5 text-[13px] font-medium"><TbIcon name="crown" :size="13" /> до 31%</span>
        </button>
      </div>

      <div class="mt-3 px-4 flex gap-[25px] overflow-x-auto no-scrollbar pt-1 pb-1">
        <button v-for="s in services" :key="s.label" class="tap shrink-0 w-[58px] flex flex-col items-center cursor-pointer" @click="s.to ? router.push(s.to) : outside()">
          <div class="size-[58px] rounded-2xl grid place-items-center" :class="s.to && 'hint ring-2 ring-[#FFDD2D]'" :style="{ background: s.bg }">
            <img :src="s.img" alt="" class="size-[35px] object-contain" :class="s.to && 'float'" />
          </div>
          <div class="mt-2 text-[12px] leading-[14px] whitespace-nowrap" :class="s.to && 'font-medium'">{{ s.label }}</div>
        </button>
      </div>

      <div class="mx-4 mt-5 rounded-3xl bg-white p-5 shadow-[var(--tb-shadow-panel)]">
        <div class="text-[13px] leading-[15px] font-medium uppercase text-[#9299A2]">Супермаркеты</div>
        <div class="mt-0.5 text-[20px] leading-[23px] font-bold">Доставка из магазинов</div>
        <div class="mt-4 flex gap-5">
          <div v-for="m in [{ img: '/img/magnit.png', t: '20 – 40 мин' }, { img: '/img/pyaterochka.png', t: '20 – 35 мин' }]" :key="m.img" class="relative">
            <img :src="m.img" alt="" class="size-20 rounded-full object-cover bg-[rgba(0,16,36,.03)]" />
            <span class="absolute -top-1 right-0 rounded-full bg-[#FFDD2D] px-1.5 h-5 inline-flex items-center text-[12px] font-medium">1%</span>
            <div class="mt-2 text-[13px] font-medium">{{ m.t }}</div>
          </div>
        </div>
        <img src="/img/perek-banner.png" alt="" class="mt-4 w-full rounded-2xl" />
      </div>
    </div>
    <template #bottom><TabBar active="city" /></template>
  </Screen>
</template>
