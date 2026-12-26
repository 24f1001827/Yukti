<template>
  <n-config-provider :theme="uiStore.isDark ? darkTheme : null" :theme-overrides="themeOverrides">
    <n-message-provider>
      <RouterView />
      <CommandPalette />
      <AdvisorDrawer />
      <Toaster :theme="uiStore.theme" rich-colors position="top-right" />
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { computed } from 'vue'
import { darkTheme, NConfigProvider, NMessageProvider } from 'naive-ui'
import { Toaster } from 'vue-sonner'
import 'vue-sonner/style.css'
import CommandPalette from '@/components/CommandPalette.vue'
import AdvisorDrawer from '@/components/AdvisorDrawer.vue'
import { useUiStore } from '@/stores/ui'

const uiStore = useUiStore()

const themeOverrides = computed(() => {
  const dark = uiStore.isDark
  return {
    common: {
      primaryColor: dark ? '#10b981' : '#059669',
      primaryColorHover: dark ? '#34d399' : '#047857',
      primaryColorPressed: '#059669',
      primaryColorSuppl: dark ? '#10b981' : '#059669',
      infoColor: dark ? '#60a5fa' : '#2563eb',
      successColor: dark ? '#34d399' : '#059669',
      warningColor: dark ? '#fbbf24' : '#d97706',
      errorColor: dark ? '#fb7185' : '#e11d48',
      bodyColor: dark ? '#090b10' : '#f8fafc',
      cardColor: dark ? '#11151e' : '#ffffff',
      modalColor: dark ? '#141923' : '#ffffff',
      popoverColor: dark ? '#171c28' : '#ffffff',
      tableColor: dark ? '#11151e' : '#ffffff',
      inputColor: dark ? '#0f131b' : '#ffffff',
      borderRadius: '9px',
      borderColor: dark ? 'rgba(255, 255, 255, 0.08)' : 'rgba(15, 23, 42, 0.10)',
      textColorBase: dark ? '#f3f5f8' : '#0f172a',
      textColor1: dark ? '#f3f5f8' : '#0f172a',
      textColor2: dark ? '#b4bcc8' : '#334155',
      textColor3: dark ? '#7c8698' : '#64748b',
      fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    },
    Button: {
      fontWeightStrong: '600',
      borderRadiusSmall: '7px',
      borderRadiusMedium: '9px',
      borderRadiusLarge: '10px',
      heightMedium: '36px',
      paddingMedium: '0 14px',
      textColorPrimary: '#ffffff',
      textColorHoverPrimary: '#ffffff',
      textColorPressedPrimary: '#ffffff',
      colorPrimary: '#059669',
      colorHoverPrimary: '#10b981',
      borderPrimary: '1px solid #10b981',
    },
    Card: {
      borderRadius: '14px',
      color: dark ? '#11151e' : '#ffffff',
      borderColor: dark ? 'rgba(255, 255, 255, 0.08)' : 'rgba(15, 23, 42, 0.08)',
    },
    Modal: {
      borderRadius: '16px',
      color: dark ? '#141923' : '#ffffff',
    },
    Input: {
      borderRadius: '9px',
      heightMedium: '36px',
      color: dark ? '#0f131b' : '#ffffff',
      colorFocus: dark ? '#0f131b' : '#ffffff',
      border: dark ? '1px solid rgba(255, 255, 255, 0.12)' : '1px solid rgba(15, 23, 42, 0.14)',
      borderHover: '1px solid #10b981',
      borderFocus: '1px solid #10b981',
      boxShadowFocus: '0 0 0 3px rgba(16, 185, 129, 0.18)',
    },
    DataTable: {
      thColor: dark ? '#0d1118' : '#f8fafc',
      thColorModal: dark ? '#0d1118' : '#f8fafc',
      thTextColor: dark ? '#7c8698' : '#64748b',
      thFontWeight: '650',
      tdColor: dark ? '#11151e' : '#ffffff',
      tdColorModal: dark ? '#141923' : '#ffffff',
      tdColorStriped: dark ? '#131822' : '#fcfcfd',
      tdColorHover: dark ? '#171d29' : '#f1f5f9',
      borderColor: dark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(15, 23, 42, 0.07)',
    },
    Tag: {
      borderRadius: '6px',
      fontWeightStrong: '600',
    },
  }
})
</script>
