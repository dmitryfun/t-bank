<script setup lang="ts">
const model = defineModel<boolean>({ required: true })
defineProps<{ disabled?: boolean }>()
</script>

<template>
  <button
    type="button" role="switch" :aria-checked="model" :disabled="disabled"
    class="relative w-[51px] h-[31px] shrink-0 rounded-full transition-colors cursor-pointer disabled:cursor-default"
    :class="model ? 'bg-[#FFDD2D]' : 'bg-[#E1E3E4]'"
    @click="model = !model"
  >
    <span class="absolute top-[2px] size-[27px] rounded-full bg-white shadow-[0_3px_8px_rgba(0,0,0,.15)] transition-all" :class="model ? 'left-[22px]' : 'left-[2px]'" />
  </button>
</template>
