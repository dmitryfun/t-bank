<script setup lang="ts">
// Круглая иконка раздела: синий круг 40 pt с белой иконкой (как «Авиабилеты» в Путешествиях).
import type { Component } from 'vue'
import TbIcon, { type TbIconName } from './TbIcon.vue'

defineProps<{ icon?: Component; tb?: TbIconName; size?: number; bg?: string; color?: string }>()
</script>

<template>
  <div class="shrink-0 rounded-full grid place-items-center" :style="{ width: `${size ?? 40}px`, height: `${size ?? 40}px`, background: bg ?? '#428BF9', color: color ?? '#fff' }">
    <TbIcon v-if="tb" :name="tb" :size="Math.round((size ?? 40) * 0.6)" />
    <component :is="icon" v-else :size="Math.round((size ?? 40) * 0.5)" :stroke-width="2.4" />
  </div>
</template>
