<script setup lang="ts">
import { money } from '../utils/format'
defineProps<{ value: number | null | undefined; sign?: boolean }>()
</script>
<template>
  <span class="tnum whitespace-nowrap">{{ sign && value && value > 0 ? '+' : '' }}{{ money(value) }}</span>
</template>
