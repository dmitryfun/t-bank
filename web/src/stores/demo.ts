import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

const KEY = 't-trips:demo'

export const useDemo = defineStore('demo', () => {
  const fromUrl = new URLSearchParams(location.search).get('demo')
  const initial = fromUrl !== null ? fromUrl !== '0' : localStorage.getItem(KEY) === '1'
  const enabled = ref<boolean>(initial)
  watch(enabled, (v) => localStorage.setItem(KEY, v ? '1' : '0'), { immediate: true })
  const toggle = () => (enabled.value = !enabled.value)
  return { enabled, toggle }
})
