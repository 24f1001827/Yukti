<template>
  <div class="shell pi-backdrop">
    <AppNav />

    <div class="shell-stage">
      <header class="topbar">
        <div class="topbar-left">
          <span class="crumb-root">Yukti</span>
          <span class="crumb-sep">/</span>
          <span class="crumb-current">{{ section || title }}</span>
        </div>

        <div class="topbar-right">
          <!-- Global Ask Yukti AI Button -->
          <button class="copilot-btn" @click="uiStore.advisorOpen = !uiStore.advisorOpen">
            <Sparkles :size="14" />
            <span>Ask Yukti</span>
            <kbd class="pi-mono">⌘J</kbd>
          </button>

          <!-- Alerts Popover -->
          <n-popover trigger="click" placement="bottom-end" :width="360">
            <template #trigger>
              <button class="icon-chip" aria-label="Notifications" @click="notifStore.fetchNotifications()">
                <Bell :size="15" />
                <span v-if="notifStore.unreadCount > 0" class="notif-pill pi-mono">{{ notifStore.unreadCount }}</span>
              </button>
            </template>
            <div class="notif-panel">
              <div class="notif-header">
                <strong>Workspace Alerts</strong>
                <div style="display: flex; gap: 8px">
                  <n-button text size="tiny" @click="notifStore.checkInventory()">Scan Stock</n-button>
                  <n-button v-if="notifStore.unreadCount > 0" text size="tiny" type="primary" @click="notifStore.markAllRead()">Mark all read</n-button>
                </div>
              </div>
              <div v-if="!notifStore.items.length" class="notif-empty">
                All clear — no stock or pricing alerts right now.
              </div>
              <div v-else class="notif-list">
                <div
                  v-for="item in notifStore.items"
                  :key="item.id"
                  class="notif-item"
                  :class="{ unread: !item.is_read, critical: item.severity === 'critical' }"
                >
                  <div class="notif-item-top">
                    <n-tag :type="item.severity === 'critical' ? 'error' : item.severity === 'warning' ? 'warning' : 'info'" size="tiny">
                      {{ item.type.replace('_', ' ') }}
                    </n-tag>
                    <div style="display: flex; gap: 6px">
                      <n-button v-if="!item.is_read" text size="tiny" @click="notifStore.markRead(item.id)">Read</n-button>
                      <n-button text size="tiny" @click="notifStore.dismiss(item.id)">Dismiss</n-button>
                    </div>
                  </div>
                  <p class="notif-title" @click="router.push('/inventory')">{{ item.title }}</p>
                  <p class="notif-msg">{{ item.message }}</p>
                </div>
              </div>
            </div>
          </n-popover>

          <!-- Theme Toggle -->
          <button
            class="icon-chip"
            :title="uiStore.isDark ? 'Switch to Daylight theme' : 'Switch to Midnight Dark theme'"
            aria-label="Toggle theme"
            @click="uiStore.toggleTheme()"
          >
            <Sun v-if="uiStore.isDark" :size="15" />
            <Moon v-else :size="15" />
          </button>

          <span class="role-chip" :class="authStore.role">{{ roleDisplay }}</span>
        </div>
      </header>

      <Motion
        as="main"
        class="shell-main"
        :initial="{ opacity: 0, y: 10 }"
        :animate="{ opacity: 1, y: 0 }"
        :transition="{ duration: 0.28, ease: 'easeOut' }"
      >
        <div v-if="title" class="shell-header">
          <div class="shell-titles">
            <h1 class="shell-title">{{ title }}</h1>
            <p v-if="subtitle" class="shell-subtitle">{{ subtitle }}</p>
          </div>
          <div v-if="$slots.actions" class="shell-actions">
            <slot name="actions" />
          </div>
        </div>

        <slot />
      </Motion>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { Bell, Moon, Sparkles, Sun } from 'lucide-vue-next'
import { NButton, NPopover, NTag } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'
import { useUiStore } from '@/stores/ui'
import AppNav from '@/components/AppNav.vue'

defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  section: { type: String, default: '' },
})

const router = useRouter()
const authStore = useAuthStore()
const notifStore = useNotificationsStore()
const uiStore = useUiStore()

const roleDisplay = computed(() => {
  if (authStore.role === 'admin') return 'Admin'
  if (authStore.role === 'employee') return 'Staff'
  return 'Owner'
})
</script>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
}

.shell-stage {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  height: 58px;
  padding: 0 36px;
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: sticky;
  top: 0;
  z-index: 40;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
}

.crumb-root {
  color: var(--ink-3);
  font-weight: 500;
}

.crumb-sep {
  color: var(--ink-4);
}

.crumb-current {
  color: var(--ink);
  font-weight: 600;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.copilot-btn {
  height: 32px;
  padding: 0 11px;
  border-radius: 8px;
  border: 1px solid var(--brand-border);
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.copilot-btn:hover {
  background: var(--brand-solid);
  color: #ffffff;
}

.copilot-btn kbd {
  font-size: 10px;
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.14);
}

.icon-chip {
  height: 32px;
  min-width: 32px;
  padding: 0 8px;
  border-radius: 8px;
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink-2);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}

.icon-chip:hover {
  border-color: var(--hairline-strong);
  color: var(--ink);
}

.notif-pill {
  background: var(--danger);
  color: #ffffff;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 999px;
}

.role-chip {
  height: 28px;
  padding: 0 9px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 650;
  display: inline-flex;
  align-items: center;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-2);
}

.shell-main {
  flex: 1;
  width: 100%;
  max-width: 1340px;
  margin: 0 auto;
  padding: 28px 36px 64px;
}

.shell-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20px;
  margin-bottom: 24px;
  flex-wrap: wrap;
}

.shell-title {
  font-size: 25px;
  font-weight: 800;
  letter-spacing: -0.03em;
  color: var(--ink);
  line-height: 1.2;
}

.shell-subtitle {
  margin-top: 4px;
  font-size: 13.5px;
  color: var(--ink-3);
  max-width: 680px;
}

.shell-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.notif-panel { max-height: 420px; display: flex; flex-direction: column; gap: 10px; }
.notif-header { display: flex; justify-content: space-between; align-items: center; padding-bottom: 8px; border-bottom: 1px solid var(--hairline); }
.notif-empty { padding: 20px 8px; text-align: center; color: var(--ink-3); font-size: 12.5px; }
.notif-list { overflow-y: auto; max-height: 340px; display: flex; flex-direction: column; gap: 8px; }
.notif-item { padding: 10px 12px; border-radius: 8px; border: 1px solid var(--hairline); background: var(--bg-subtle); }
.notif-item.unread { border-color: var(--brand-border); background: var(--surface); }
.notif-item.critical.unread { border-color: var(--danger-border); }
.notif-item-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.notif-title { margin: 0 0 2px; font-size: 12.5px; font-weight: 650; cursor: pointer; color: var(--ink); }
.notif-msg { margin: 0; font-size: 12px; color: var(--ink-2); line-height: 1.4; }

@media (max-width: 960px) {
  .shell { flex-direction: column; }
  .topbar { padding: 0 16px; }
  .copilot-btn kbd { display: none; }
  .shell-main { padding: 20px 16px 48px; }
}
</style>
