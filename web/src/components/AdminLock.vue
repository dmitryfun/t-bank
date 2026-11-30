<script setup lang="ts">
// Замок на месте кнопок управления: смотреть можно всем, управлять — после входа администратора.
import { Lock } from 'lucide-vue-next'
import { useAdmin } from '../stores/admin'

defineProps<{ dark?: boolean; text?: string }>()
const admin = useAdmin()
</script>

<template>
  <button
    type="button"
    class="inline-flex items-center gap-1.5 h-9 px-3 rounded-xl text-sm font-medium cursor-pointer transition"
    :class="dark ? 'bg-white/5 hover:bg-white/10 text-zinc-300 border border-white/10' : 'bg-bg hover:bg-line text-muted border border-line'"
    title="Управление стендом доступно только администратору"
    @click="admin.login()"
  >
    <Lock :size="14" /> {{ text ?? 'Управление — после входа' }}
  </button>
</template>
