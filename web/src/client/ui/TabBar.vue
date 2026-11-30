<script setup lang="ts">
// Таб-бар веб-версии Т-Банка: оригинальные иконки 28 pt, подпись 13 px, полупрозрачный фон с размытием.
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import TbIcon, { type TbIconName } from './TbIcon.vue'
import { useToasts } from '../../stores/toast'

const props = defineProps<{ active: 'home' | 'city' }>()
const router = useRouter()
const toasts = useToasts()
const tabs: { id: string; icon: TbIconName; label: string; to?: string; badge?: number }[] = [
  { id: 'home', icon: 'home', label: 'Главная', to: '/' },
  { id: 'pay', icon: 'payments', label: 'Платежи', badge: 1 },
  { id: 'city', icon: 'city', label: 'Город', to: '/city' },
  { id: 'chat', icon: 'chat', label: 'Чат' },
  { id: 'shop', icon: 'shop', label: 'Витрина' },
]
const bounced = ref<string | null>(null)
function go(t: (typeof tabs)[number]) {
  bounced.value = null
  requestAnimationFrame(() => (bounced.value = t.id))
  if (t.to) router.push(t.to)
  else toasts.info('Этот раздел вне прототипа', 'Путь кейса: Главная → Город → Путешествия')
}
</script>

<template>
  <nav class="shrink-0 h-[64px] bg-[rgba(246,247,248,.85)] backdrop-blur-xl grid grid-cols-5 relative z-10">
    <button
      v-for="t in tabs" :key="t.id"
      class="flex flex-col items-center justify-center gap-[3px] cursor-pointer relative"
      :class="props.active === t.id ? 'text-[#428BF9]' : 'text-[#9299A2]'"
      @click="go(t)"
    >
      <span class="relative" :class="bounced === t.id && 'bounce'">
        <TbIcon :name="t.icon" :size="28" />
        <span v-if="t.badge" class="absolute -top-1 -right-2 min-w-[18px] h-[18px] px-1 rounded-full bg-[#F52222] text-white text-[11px] font-bold grid place-items-center">{{ t.badge }}</span>
      </span>
      <span class="text-[11px] leading-[13px]">{{ t.label }}</span>
    </button>
  </nav>
</template>
