<script setup lang="ts">
// Навбар раздела Путешествий: оригинальная стрелка назад синим и заголовок 20/Medium.
import { useRouter } from 'vue-router'
import TbIcon from './TbIcon.vue'

const props = defineProps<{ title?: string; back?: string }>()
const router = useRouter()
function goBack() {
  if (props.back) router.push(props.back)
  else if (window.history.length > 1) router.back()
  else router.push('/')
}
</script>

<template>
  <div class="h-14 shrink-0 flex items-center gap-4 px-4 bg-white relative z-10">
    <button class="size-9 -ml-1.5 grid place-items-center text-[#428BF9] cursor-pointer rounded-full active:bg-[#428BF9]/10 transition" aria-label="Назад" @click="goBack">
      <TbIcon name="back" :size="24" />
    </button>
    <Transition name="title" appear>
      <div v-if="title" :key="title" class="text-[20px] leading-[23px] font-medium text-[#333] truncate">{{ title }}</div>
    </Transition>
    <div class="ml-auto flex items-center gap-3"><slot name="right" /></div>
  </div>
</template>

<style scoped>
.title-enter-active { transition: opacity .3s .1s, transform .3s .1s cubic-bezier(.2, .8, .2, 1); }
.title-enter-from { opacity: 0; transform: translateX(10px); }
</style>
