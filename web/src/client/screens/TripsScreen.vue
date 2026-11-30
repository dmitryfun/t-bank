<script setup lang="ts">
// Поездки: заказы, оформленные с этого устройства.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ChevronRight } from 'lucide-vue-next'
import Screen from '../ui/Screen.vue'
import NavBar from '../ui/NavBar.vue'
import { api, type Order } from '../../api'
import { dateRange, myTrips, useDraft } from '../draft'
import { money } from '../../utils/format'

const router = useRouter()
const store = useDraft()
const list = ref<Order[] | null>(null)

onMounted(async () => {
  store.loadCities()
  const res = await Promise.allSettled(myTrips().map((id) => api.order(id)))
  list.value = res.filter((r): r is PromiseFulfilledResult<Order> => r.status === 'fulfilled').map((r) => r.value)
})

const chip: Record<string, { t: string; c: string }> = {
  PROCESSING: { t: 'Оформляем', c: 'bg-[#FFF2B8] text-[#333]' },
  AWAITING_CUSTOMER: { t: 'Нужно решение', c: 'bg-[#FFE1C2] text-[#EF8007]' },
  COMPENSATING: { t: 'Отменяем', c: 'bg-[#FFE1C2] text-[#EF8007]' },
  CONFIRMED: { t: 'Оформлена', c: 'bg-[#D9F5E1] text-[#00872A]' },
  CANCELLED: { t: 'Отменена', c: 'bg-[#0010240F] text-[#6B7076]' },
  REQUIRES_ATTENTION: { t: 'Проверяем', c: 'bg-[#FFE1C2] text-[#EF8007]' },
}
</script>

<template>
  <Screen>
    <template #nav><NavBar title="Поездки" back="/travel" /></template>
    <div class="px-4 pt-2 pb-6 space-y-3">
      <div v-if="list && !list.length" class="rounded-3xl p-5 text-white bg-gradient-to-b from-[#FF7C13] to-[#FFAD56] relative overflow-hidden h-[120px]">
        <div class="text-[20px] font-bold">Пока нет поездок</div>
        <div class="mt-1 text-[15px] text-[#FEE0C8] pr-24">Соберите первую — перелёт, отель и трансфер одной оплатой</div>
        <img src="/img/trips_suitcase.png" alt="" class="absolute -right-3 -bottom-4 w-28" />
      </div>
      <button
        v-for="o in list ?? []" :key="o.id"
        class="w-full text-left rounded-3xl bg-white p-4 shadow-[0_6px_34px_rgba(0,0,0,.12)] flex items-center gap-3 cursor-pointer"
        @click="router.push(`/trip/${o.id}`)"
      >
        <div class="flex-1 min-w-0">
          <div class="text-[17px] font-bold text-[#333]">{{ store.cityName(o.trip.from) }} → {{ store.cityName(o.trip.to) }}</div>
          <div class="text-[13px] text-[#9299A2]">{{ dateRange(o.trip.date_from, o.trip.date_to) }} · {{ money(o.captured_amount ?? o.total_amount) }}</div>
        </div>
        <span class="rounded-full px-2.5 h-6 inline-flex items-center text-[12px] font-medium" :class="chip[o.status]?.c">{{ chip[o.status]?.t ?? o.status }}</span>
        <ChevronRight :size="18" class="text-[#9299A2]" />
      </button>
      <button class="w-full h-14 rounded-2xl bg-[#FFDD2D] text-[17px] font-medium text-[#333] cursor-pointer" @click="router.push('/trip/new')">Собрать поездку</button>
    </div>
  </Screen>
</template>
