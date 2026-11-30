<script setup lang="ts">
// Оболочка мобильного клиента. На телефоне — во весь экран. На компьютере — в рамке iPhone,
// а справа короткая подсказка для эксперта и ссылки «под капот» (монитор, журнал заказа).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import './client.css'
import { Activity, Wrench, ScrollText, Smartphone } from 'lucide-vue-next'

const route = useRoute()
const router = useRouter()

// Направление анимации: вперёд по пути (въезд справа), назад (уезжает вправо), между табами — растворение
const DEPTH: Record<string, number> = { home: 0, city: 0, travel: 1, trips: 2, build: 2, cart: 3, trip: 4 }
const transition = ref('tab')
const stopGuard = router.beforeEach((to, from) => {
  const a = DEPTH[String(from.name)] ?? 0, b = DEPTH[String(to.name)] ?? 0
  transition.value = b > a ? 'fwd' : b < a ? 'back' : 'tab'
})
onBeforeUnmount(stopGuard)
const wide = ref(false)
const mq = window.matchMedia('(min-width: 900px) and (min-height: 700px)')
const sync = () => (wide.value = mq.matches)
onMounted(() => { sync(); mq.addEventListener('change', sync) })
onBeforeUnmount(() => mq.removeEventListener('change', sync))

const now = ref(new Date())
const t = window.setInterval(() => (now.value = new Date()), 15000)
onBeforeUnmount(() => window.clearInterval(t))
const clock = computed(() => now.value.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }))

const orderId = computed(() => (route.name === 'trip' ? String(route.params.id) : null))
const host = location.host
</script>

<template>
  <div v-if="!wide" class="tb h-[100dvh] overflow-hidden relative bg-white">
    <RouterView v-slot="{ Component, route: r }">
      <Transition :name="transition">
        <component :is="Component" :key="r.path" />
      </Transition>
    </RouterView>
  </div>

  <div v-else class="min-h-screen bg-[#ECEEF1] flex items-center justify-center gap-14 px-8 py-6">
    <!-- iPhone 15: 393 × 852 pt -->
    <div class="relative shrink-0 w-[393px] h-[852px] rounded-[56px] bg-black p-[10px] shadow-[0_40px_80px_-20px_rgba(16,24,40,.35)]">
      <div class="tb relative h-full w-full overflow-hidden rounded-[46px] bg-white flex flex-col">
        <div class="h-[50px] shrink-0 flex items-center justify-between px-8 pt-1 text-[15px] font-semibold text-black bg-white z-10">
          <span class="tnum">{{ clock }}</span>
          <div class="absolute left-1/2 -translate-x-1/2 top-[11px] h-[30px] w-[118px] rounded-full bg-black" />
          <span class="flex items-center gap-1.5">
            <svg width="18" height="12" viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1" /><rect x="5" y="5" width="3" height="7" rx="1" /><rect x="10" y="2.5" width="3" height="9.5" rx="1" /><rect x="15" y="0" width="3" height="12" rx="1" /></svg>
            <svg width="26" height="12" viewBox="0 0 26 12"><rect x=".5" y=".5" width="22" height="11" rx="3" fill="none" stroke="currentColor" opacity=".4" /><rect x="2" y="2" width="17" height="8" rx="2" /><rect x="23.5" y="4" width="1.5" height="4" rx=".7" opacity=".4" /></svg>
          </span>
        </div>
        <div class="relative flex-1 min-h-0 overflow-hidden">
          <RouterView v-slot="{ Component, route: r }">
            <Transition :name="transition">
              <component :is="Component" :key="r.path" />
            </Transition>
          </RouterView>
        </div>
        <div class="h-[26px] shrink-0 grid place-items-center bg-white"><div class="h-[5px] w-[134px] rounded-full bg-black" /></div>
      </div>
    </div>

    <aside class="w-[360px] text-[#333]">
      <div class="inline-flex items-center gap-2 rounded-full bg-white px-3 h-8 text-sm font-medium shadow-sm">
        <span class="size-2 rounded-full bg-[#00B92D]" /> Живой прототип, не макет
      </div>
      <h1 class="mt-4 text-[32px] leading-[36px] font-bold">Т-Путешествия:<br>поездка целиком</h1>
      <p class="mt-3 text-[15px] leading-[22px] text-[#5B6068]">
        Слева приложение клиента. Каждое нажатие — настоящий запрос: заказ проходит через оркестратор Saga,
        а авиакомпания, отель, трансфер, страховая и банк — имитаторы, которые умеют отказывать и зависать.
      </p>
      <ol class="mt-5 space-y-2 text-[15px] leading-[21px]">
        <li><b>1.</b> Главная → баннер «Поездка целиком» (или Город → Путешествия)</li>
        <li><b>2.</b> Соберите поездку, в корзине выберите, что сломать у партнёра</li>
        <li><b>3.</b> Оплатите и смотрите, как система спасает заказ</li>
      </ol>
      <div class="mt-6 grid gap-2">
        <a href="/monitor" target="_blank" class="flex items-center gap-3 rounded-2xl bg-[#16181B] text-white px-4 h-14 font-medium hover:bg-black transition">
          <Activity :size="20" class="text-[#FFDD2D]" /> Монитор оркестратора <span class="ml-auto text-xs text-zinc-400">живые логи</span>
        </a>
        <RouterLink v-if="orderId" :to="`/orders/${orderId}`" target="_blank" class="flex items-center gap-3 rounded-2xl bg-white px-4 h-14 font-medium hover:bg-[#F6F7F8] transition">
          <ScrollText :size="20" class="text-[#428BF9]" /> Журнал этого заказа <span class="ml-auto text-xs text-[#9299A2]">для инженера</span>
        </RouterLink>
        <RouterLink to="/console" class="flex items-center gap-3 rounded-2xl bg-white px-4 h-14 font-medium hover:bg-[#F6F7F8] transition">
          <Wrench :size="20" class="text-[#428BF9]" /> Панель инженера <span class="ml-auto text-xs text-[#9299A2]">заказы, хаос, оператор</span>
        </RouterLink>
      </div>
      <p class="mt-5 flex items-center gap-2 text-sm text-[#9299A2]"><Smartphone :size="16" /> С телефона: {{ host }}</p>
    </aside>
  </div>
</template>
