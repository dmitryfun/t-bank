<script setup lang="ts">
import { useRouter } from 'vue-router'
import { Circle, Diamond, MessageSquare, LayoutGrid } from 'lucide-vue-next'
import { useToasts } from '../../stores/toast'

const props = defineProps<{ active: 'home' | 'city' }>()
const router = useRouter()
const toasts = useToasts()
const tabs = [
  { id: 'home', label: 'Главная', to: '/' },
  { id: 'pay', label: 'Платежи' },
  { id: 'city', label: 'Город', to: '/city' },
  { id: 'chat', label: 'Чат' },
  { id: 'shop', label: 'Витрина' },
] as const
function go(t: (typeof tabs)[number]) {
  if ('to' in t) router.push(t.to)
  else toasts.info('Этот раздел вне прототипа', 'Сценарий кейса: Главная → Город → Путешествия')
}
</script>

<template>
  <nav class="shrink-0 h-[60px] bg-white border-t border-[#0010240F] grid grid-cols-5">
    <button
      v-for="t in tabs" :key="t.id"
      class="flex flex-col items-center justify-center gap-0.5 cursor-pointer"
      :class="props.active === t.id ? 'text-[#428BF9]' : 'text-[#9299A2]'"
      @click="go(t)"
    >
      <svg v-if="t.id === 'home'" width="24" height="24" viewBox="0 0 24 24"><path d="M12 2.5 4 5.5v6.2c0 4.9 3.4 8.6 8 9.8 4.6-1.2 8-4.9 8-9.8V5.5l-8-3Z" fill="currentColor" /></svg>
      <Circle v-else-if="t.id === 'pay'" :size="22" :stroke-width="3" />
      <Diamond v-else-if="t.id === 'city'" :size="22" :stroke-width="2.6" :fill="props.active === 'city' ? 'currentColor' : 'none'" />
      <MessageSquare v-else-if="t.id === 'chat'" :size="22" :stroke-width="2.4" />
      <LayoutGrid v-else :size="22" :stroke-width="2.4" />
      <span class="text-[10px] font-medium leading-3">{{ t.label }}</span>
    </button>
  </nav>
</template>
