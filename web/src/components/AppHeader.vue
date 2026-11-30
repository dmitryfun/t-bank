<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { Plus, LayoutDashboard, Headset, FlaskConical, Activity, Smartphone } from 'lucide-vue-next'
import Logo from './Logo.vue'
import WorkerIndicator from './WorkerIndicator.vue'
import { useDemo } from '../stores/demo'
import { useAdmin } from '../stores/admin'
import { Lock, LockOpen } from 'lucide-vue-next'

const admin = useAdmin()

const demo = useDemo()
const { enabled } = storeToRefs(demo)
const links = computed(() => [
  { to: '/', label: 'Клиент', icon: Smartphone, exact: true },
  { to: '/console', label: 'Новая поездка', icon: Plus },
  { to: '/dashboard', label: 'Заказы', icon: LayoutDashboard },
  { to: '/ops', label: 'Оператор', icon: Headset },
  { to: '/monitor', label: 'Монитор', icon: Activity },
  ...(enabled.value ? [{ to: '/chaos', label: 'Хаос', icon: FlaskConical, demo: true }] : []),
])
</script>

<template>
  <header class="sticky top-0 z-40 bg-white/85 backdrop-blur-xl border-b border-line">
    <div class="max-w-[1440px] mx-auto px-4 lg:px-6 h-16 flex items-center gap-3 lg:gap-6">
      <Logo />
      <nav class="flex items-center gap-1 overflow-x-auto no-scrollbar min-w-0">
        <RouterLink
          v-for="l in links" :key="l.to" :to="l.to"
          class="inline-flex items-center gap-1.5 h-9 px-3 rounded-xl text-sm font-medium text-ink-2 hover:bg-bg transition whitespace-nowrap"
          :exact-active-class="l.exact ? '!bg-ink !text-white' : ''"
          :active-class="l.exact ? '' : '!bg-ink !text-white'"
        >
          <component :is="l.icon" :size="16" />
          <span class="hidden md:inline">{{ l.label }}</span>
          <span v-if="'demo' in l" class="hidden md:inline rounded-md bg-ty text-ink text-[10px] font-bold px-1.5 leading-4">демо</span>
        </RouterLink>
      </nav>
      <div class="ml-auto flex items-center gap-3 shrink-0">
        <button
          v-if="admin.required"
          class="inline-flex items-center gap-1.5 h-9 px-3 rounded-xl text-sm font-medium cursor-pointer transition"
          :class="admin.admin ? 'bg-ty text-ink' : 'bg-bg text-ink-2 hover:bg-line'"
          :title="admin.admin ? 'Выйти из режима администратора' : 'Вход администратора стенда'"
          @click="admin.admin ? admin.logout() : admin.login()"
        >
          <component :is="admin.admin ? LockOpen : Lock" :size="15" />
          <span class="hidden md:inline">{{ admin.admin ? 'Админ' : 'Вход' }}</span>
        </button>
        <div class="hidden lg:block"><WorkerIndicator /></div>
        <button
          class="inline-flex items-center gap-2 h-9 pl-3 pr-1.5 rounded-xl text-sm font-medium cursor-pointer transition"
          :class="enabled ? 'bg-ink text-white' : 'bg-bg text-ink-2 hover:bg-line'"
          title="Демо-режим: панель хаоса, тройная оплата"
          @click="demo.toggle()"
        >
          Демо
          <span class="relative w-9 h-6 rounded-full transition" :class="enabled ? 'bg-ty' : 'bg-zinc-300'">
            <span class="absolute top-1 size-4 rounded-full bg-white shadow transition-all" :class="enabled ? 'left-4 !bg-ink' : 'left-1'" />
          </span>
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.no-scrollbar::-webkit-scrollbar { display: none; }
</style>
