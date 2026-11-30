<script setup lang="ts">
// A2 · Город. Витрина сервисов; ведёт дальше только плитка «Путешествия».
import { useRouter } from 'vue-router'
import { ChevronDown, Receipt } from 'lucide-vue-next'
import Screen from '../ui/Screen.vue'
import TabBar from '../ui/TabBar.vue'
import { useToasts } from '../../stores/toast'

const router = useRouter()
const toasts = useToasts()
const outside = () => toasts.info('Этот раздел вне прототипа', 'Нажмите «Путешествия»')
const services = [
  { img: '/img/afisha.png', label: 'Афиша' },
  { img: '/img/travel.png', label: 'Путешествия', to: '/travel' },
  { img: '/img/prizograd.png', label: 'Призоград' },
  { img: '/img/buyAuto.png', label: 'Купить авто' },
  { img: '/img/t-shop.png', label: 'T-Shop' },
]
</script>

<template>
  <Screen>
    <div class="px-4 pt-2 pb-6">
      <div class="flex items-center h-11">
        <div class="text-[30px] font-bold text-[#333] flex items-center gap-1">Москва <ChevronDown :size="24" /></div>
        <span class="ml-auto inline-flex items-center gap-1.5 rounded-full bg-[#428BF9] text-white h-[30px] px-3 text-[13px] font-medium"><Receipt :size="15" /> Заказы</span>
      </div>

      <div class="mt-4 grid grid-cols-2 gap-3">
        <button class="relative row-span-2 h-[172px] rounded-2xl bg-[#00102408] overflow-hidden text-left p-3 cursor-pointer" @click="outside">
          <div class="text-[14px] font-medium text-[#333]">Топливо</div>
          <img src="/img/fuel-l-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <span class="absolute left-3 bottom-3 rounded-full bg-[#FFDD2D] px-2 h-6 inline-flex items-center text-[13px] font-medium text-[#333]">♛ до 6%</span>
        </button>
        <button class="relative h-20 rounded-2xl bg-[#00102408] overflow-hidden text-left p-3 cursor-pointer" @click="outside">
          <img src="/img/grocery-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <span class="absolute left-3 bottom-2 rounded-full bg-[#FFDD2D] px-1.5 h-5 inline-flex items-center text-[12px] font-medium text-[#333]">♛ 1%</span>
        </button>
        <button class="relative h-20 rounded-2xl bg-[#00102408] overflow-hidden text-left p-3 cursor-pointer" @click="outside">
          <img src="/img/shopping-s-light.png" alt="" class="absolute inset-0 w-full h-full object-cover" />
          <span class="absolute left-3 bottom-2 rounded-full bg-[#FFDD2D] px-1.5 h-5 inline-flex items-center text-[12px] font-medium text-[#333]">♛ до 31%</span>
        </button>
      </div>

      <div class="mt-4 -mx-4 px-4 flex gap-[25px] overflow-x-auto no-scrollbar">
        <button v-for="s in services" :key="s.label" class="shrink-0 w-[58px] flex flex-col items-center cursor-pointer" @click="s.to ? router.push(s.to) : outside()">
          <div class="size-[58px] rounded-2xl grid place-items-center transition" :class="s.to ? 'bg-[#FFDD2D] ring-4 ring-[#FFDD2D]/30 animate-pulse-soft' : 'bg-[#00102408]'">
            <img :src="s.img" alt="" class="size-[35px] object-contain" />
          </div>
          <div class="mt-1.5 text-[12px] leading-[14px] text-[#333] whitespace-nowrap">{{ s.label }}</div>
        </button>
      </div>

      <div class="mt-5 rounded-3xl bg-white p-5 shadow-[0_6px_34px_rgba(0,0,0,.12)]">
        <div class="text-[13px] font-medium uppercase text-[#9299A2]">Супермаркеты</div>
        <div class="text-[20px] font-bold text-[#333]">Доставка из магазинов</div>
        <div class="mt-4 flex gap-5">
          <div v-for="m in [{ img: '/img/magnit.png', t: '20 – 40 мин' }, { img: '/img/pyaterochka.png', t: '20 – 35 мин' }]" :key="m.img" class="relative">
            <img :src="m.img" alt="" class="size-[66px] rounded-full object-cover" />
            <span class="absolute -top-1 right-0 rounded-md bg-[#FFDD2D] px-1 text-[11px] font-bold text-[#333]">1%</span>
            <div class="mt-2 text-[13px] text-[#333]">{{ m.t }}</div>
          </div>
        </div>
        <img src="/img/perek-banner.png" alt="" class="mt-4 w-full rounded-2xl" />
      </div>
    </div>
    <template #bottom><TabBar active="city" /></template>
  </Screen>
</template>

<style scoped>
@keyframes pulse-soft { 0%, 100% { box-shadow: 0 0 0 0 rgba(255, 221, 45, .55); } 50% { box-shadow: 0 0 0 8px rgba(255, 221, 45, 0); } }
.animate-pulse-soft { animation: pulse-soft 1.8s ease-in-out infinite; }
</style>
