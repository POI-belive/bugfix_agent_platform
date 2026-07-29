import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ThemeMode = 'light' | 'dark'

const STORAGE_KEY = 'bugfix-platform-theme'

export const usePreferenceStore = defineStore('preferences', () => {
  const theme = ref<ThemeMode>(
    (localStorage.getItem(STORAGE_KEY) as ThemeMode | null) ?? 'light',
  )

  function applyTheme(): void {
    document.documentElement.dataset.theme = theme.value
  }

  function toggleTheme(): void {
    theme.value = theme.value === 'light' ? 'dark' : 'light'
    localStorage.setItem(STORAGE_KEY, theme.value)
    applyTheme()
  }

  return { theme, applyTheme, toggleTheme }
})
