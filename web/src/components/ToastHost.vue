<script setup lang="ts">
import { CircleCheck, CircleX, Info, TriangleAlert, X } from 'lucide-vue-next'
import { useToasts } from '../stores/toast'
const t = useToasts()
const icons = { success: CircleCheck, error: CircleX, info: Info, warning: TriangleAlert }
const colors = { success: 'text-emerald-500', error: 'text-red-500', info: 'text-sky-500', warning: 'text-orange-500' }
</script>
<template>
  <div class="fixed z-[100] bottom-4 right-4 left-4 sm:left-auto sm:w-[380px] flex flex-col gap-2 pointer-events-none">
    <TransitionGroup name="fade">
      <div v-for="x in t.items" :key="x.id" class="pointer-events-auto bg-ink text-white rounded-2xl px-4 py-3 shadow-[var(--shadow-lift)] flex gap-3 items-start">
        <component :is="icons[x.kind]" :size="20" class="shrink-0 mt-0.5" :class="colors[x.kind]" />
        <div class="min-w-0 flex-1">
          <div class="font-semibold text-[15px] leading-snug">{{ x.title }}</div>
          <div v-if="x.text" class="text-sm text-white/70 mt-0.5 break-words">{{ x.text }}</div>
        </div>
        <button class="text-white/50 hover:text-white cursor-pointer" @click="t.dismiss(x.id)"><X :size="16" /></button>
      </div>
    </TransitionGroup>
  </div>
</template>
