<script setup lang="ts">
// Нижняя шторка поверх экрана (внутри рамки телефона, а не всего окна).
const open = defineModel<boolean>({ required: true })
defineProps<{ dismissible?: boolean }>()
</script>

<template>
  <Transition name="sheet-fade">
    <div v-if="open" class="absolute inset-0 z-30 bg-black/40 backdrop-blur-[2px]" @click="dismissible !== false && (open = false)" />
  </Transition>
  <Transition name="sheet-up">
    <div v-if="open" class="absolute inset-x-0 -bottom-10 z-40 bg-white rounded-t-[28px] px-4 pt-2 pb-[60px] max-h-[92%] overflow-y-auto no-scrollbar shadow-[0_-10px_40px_rgba(0,0,0,.14)]">
      <div class="mx-auto mb-3 h-[5px] w-9 rounded-full bg-[#E1E3E4]" />
      <slot />
    </div>
  </Transition>
</template>

<style scoped>
.sheet-fade-enter-active, .sheet-fade-leave-active { transition: opacity .25s; }
.sheet-fade-enter-from, .sheet-fade-leave-to { opacity: 0; }
.sheet-up-enter-active { transition: transform .5s cubic-bezier(.18, 1.25, .4, 1); }
.sheet-up-leave-active { transition: transform .25s cubic-bezier(.4, 0, 1, 1); }
.sheet-up-enter-from, .sheet-up-leave-to { transform: translateY(100%); }
</style>
