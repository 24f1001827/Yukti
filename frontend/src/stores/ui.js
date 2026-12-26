import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

export const useUiStore = defineStore('ui', () => {
  const saved = typeof window !== 'undefined' ? localStorage.getItem('yukti_theme') : null
  const theme = ref(saved === 'light' ? 'light' : 'dark')
  const commandOpen = ref(false)
  const advisorOpen = ref(false)
  const advisorPendingPrompt = ref(null)
  const sidebarCollapsed = ref(false)

  const isDark = computed(() => theme.value === 'dark')

  function applyDomTheme(val) {
    if (typeof document === 'undefined') return
    document.documentElement.setAttribute('data-theme', val)
    document.documentElement.classList.toggle('dark', val === 'dark')
  }

  function toggleTheme() {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
  }

  function setTheme(val) {
    theme.value = val === 'light' ? 'light' : 'dark'
  }

  function openAdvisor(prompt = '', autoSend = true) {
    advisorOpen.value = true
    if (prompt && prompt.trim()) {
      advisorPendingPrompt.value = { text: prompt.trim(), autoSend, ts: Date.now() }
    }
  }

  function clearPendingPrompt() {
    advisorPendingPrompt.value = null
  }

  watch(
    theme,
    (val) => {
      if (typeof window !== 'undefined') localStorage.setItem('yukti_theme', val)
      applyDomTheme(val)
    },
    { immediate: true }
  )

  return {
    theme,
    isDark,
    commandOpen,
    advisorOpen,
    advisorPendingPrompt,
    sidebarCollapsed,
    toggleTheme,
    setTheme,
    openAdvisor,
    clearPendingPrompt,
  }
})
