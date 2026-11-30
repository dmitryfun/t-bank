<script setup lang="ts">
// Каркас экрана: верхняя панель, прокручиваемое тело, нижняя зона (кнопка или таб-бар).
defineProps<{ bg?: string }>()
</script>

<template>
  <div class="relative h-full flex flex-col" :style="{ background: bg ?? '#FFFFFF' }">
    <slot name="nav" />
    <div class="flex-1 min-h-0 overflow-y-auto overflow-x-hidden overscroll-contain no-scrollbar">
      <slot />
    </div>
    <slot name="bottom" />
  </div>
</template>
