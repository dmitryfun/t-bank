<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft } from 'lucide-vue-next'

const props = defineProps<{ title?: string; back?: string }>()
const router = useRouter()
function goBack() {
  if (props.back) router.push(props.back)
  else if (window.history.length > 1) router.back()
  else router.push('/')
}
</script>

<template>
  <div class="h-14 shrink-0 flex items-center gap-4 px-4 bg-white">
    <button class="size-8 -ml-1 grid place-items-center text-[#428BF9] cursor-pointer active:opacity-60" aria-label="Назад" @click="goBack">
      <ArrowLeft :size="24" :stroke-width="2.2" />
    </button>
    <div v-if="title" class="text-[20px] font-medium text-[#333] truncate">{{ title }}</div>
    <div class="ml-auto flex items-center gap-3"><slot name="right" /></div>
  </div>
</template>
