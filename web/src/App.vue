<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppHeader from './components/AppHeader.vue'
import ToastHost from './components/ToastHost.vue'
import { useAdmin } from './stores/admin'

useAdmin().check()

const route = useRoute()
const bare = computed(() => Boolean(route.meta.bare))
</script>

<template>
  <div class="min-h-screen flex flex-col">
    <AppHeader v-if="!bare" />
    <main class="flex-1">
      <RouterView v-slot="{ Component, route }">
        <Transition name="fade" mode="out-in">
          <component :is="Component" :key="route.matched[0]?.path ?? route.path" />
        </Transition>
      </RouterView>
    </main>
    <footer v-if="!bare" class="text-center text-xs text-muted py-6">Т-Путешествия · составное бронирование · оркестрация Saga · хакатон-прототип</footer>
    <ToastHost />
  </div>
</template>
