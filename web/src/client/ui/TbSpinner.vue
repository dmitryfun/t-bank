<script setup lang="ts">
// Жёлтая дуга-спиннер, как при загрузке разделов в приложении Т-Банка.
defineProps<{ size?: number }>()
</script>

<template>
  <svg class="tb-spinner" :width="size ?? 40" :height="size ?? 40" viewBox="0 0 40 40" fill="none">
    <circle cx="20" cy="20" r="17" stroke="#FFDD2D" stroke-width="3.5" stroke-linecap="round" stroke-dasharray="80 107" />
  </svg>
</template>
