<script setup lang="ts">
import type { Component } from 'vue'
defineProps<{ icon: Component; size?: number; bg?: string; color?: string }>()
</script>

<template>
  <div class="shrink-0 rounded-full grid place-items-center" :style="{ width: `${size ?? 40}px`, height: `${size ?? 40}px`, background: bg ?? '#428BF9', color: color ?? '#fff' }">
    <component :is="icon" :size="Math.round((size ?? 40) * 0.5)" :stroke-width="2.4" />
  </div>
</template>
