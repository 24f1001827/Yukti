<template>
  <aside class="rail">
    <div class="rail-head">
      <button class="brand-btn" aria-label="Go to Overview" @click="router.push('/dashboard')">
        <YuktiLogo :subtitle="`${roleLabel} Workspace`" />
      </button>

      <button class="mobile-menu-btn" aria-label="Toggle menu" @click="mobileOpen = !mobileOpen">
        <Menu :size="19" />
      </button>
    </div>

    <!-- Quick Search Command Trigger -->
    <div class="rail-cmd-wrap">
      <button class="rail-cmd-btn" @click="uiStore.commandOpen = true">
        <Search :size="14" />
        <span>Jump or search…</span>
        <kbd class="pi-mono">⌘K</kbd>
      </button>
    </div>

    <nav class="rail-nav" :class="{ open: mobileOpen }">
      <div class="rail-section">
        <span class="rail-section-label">Intelligence</span>
        <router-link to="/dashboard" class="rail-link" @click="mobileOpen = false">
          <LayoutDashboard :size="16" class="rail-icon" />
          <span>Overview</span>
        </router-link>
        <router-link to="/decision-lab" class="rail-link" @click="mobileOpen = false">
          <Compass :size="16" class="rail-icon" />
          <span>Decision Lab</span>
        </router-link>
        <button
          v-if="latestJobId"
          class="rail-link"
          :class="{ 'router-link-active': isPredictionsRoute }"
          @click="goToInsights"
        >
          <TrendingUp :size="16" class="rail-icon" />
          <span>Price Simulator</span>
          <span class="live-dot" title="Active forecast"></span>
        </button>
        <router-link to="/ab-tests" class="rail-link" @click="mobileOpen = false">
          <FlaskConical :size="16" class="rail-icon" />
          <span>Price Experiments</span>
        </router-link>
        <router-link to="/reports" class="rail-link" @click="mobileOpen = false">
          <FileSpreadsheet :size="16" class="rail-icon" />
          <span>Executive Reports</span>
        </router-link>
      </div>

      <div class="rail-section">
        <span class="rail-section-label">Operations</span>
        <router-link to="/products" class="rail-link" @click="mobileOpen = false">
          <Package :size="16" class="rail-icon" />
          <span>Catalog</span>
        </router-link>
        <router-link to="/orders" class="rail-link" @click="mobileOpen = false">
          <ShoppingBag :size="16" class="rail-icon" />
          <span>Sales &amp; Orders</span>
        </router-link>
        <router-link to="/inventory" class="rail-link" @click="mobileOpen = false">
          <Boxes :size="16" class="rail-icon" />
          <span>Inventory Health</span>
        </router-link>
      </div>

      <div v-if="authStore.canManage" class="rail-section">
        <span class="rail-section-label">Workspace</span>
        <router-link to="/team" class="rail-link" @click="mobileOpen = false">
          <Users :size="16" class="rail-icon" />
          <span>Team Access</span>
        </router-link>
        <router-link v-if="authStore.isAdmin" to="/admin" class="rail-link" @click="mobileOpen = false">
          <ShieldCheck :size="16" class="rail-icon" />
          <span>Admin Console</span>
        </router-link>
      </div>

      <div class="mobile-signout">
        <span class="mobile-user-name">{{ authStore.user?.name }}</span>
        <n-button size="small" @click="handleLogout">Sign out</n-button>
      </div>
    </nav>

    <div class="rail-foot">
      <div class="profile-row">
        <img v-if="authStore.user?.profile_picture" :src="authStore.user.profile_picture" class="profile-avatar" alt="" />
        <div v-else class="profile-initials">{{ initials }}</div>
        <div class="profile-meta">
          <p class="profile-name">{{ authStore.user?.name || 'Account' }}</p>
          <p class="profile-email">{{ authStore.user?.email }}</p>
        </div>
        <button class="signout-icon-btn" title="Sign out" aria-label="Sign out" @click="handleLogout">
          <LogOut :size="15" />
        </button>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Boxes,
  Compass,
  FileSpreadsheet,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Search,
  ShieldCheck,
  ShoppingBag,
  TrendingUp,
  Users,
} from 'lucide-vue-next'
import { NButton } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'
import { useTrainingStore } from '@/stores/training'
import { useUiStore } from '@/stores/ui'
import YuktiLogo from '@/components/YuktiLogo.vue'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const notifStore = useNotificationsStore()
const trainingStore = useTrainingStore()
const uiStore = useUiStore()
const mobileOpen = ref(false)

const isPredictionsRoute = computed(() => route.name === 'predictions')

const latestJobId = computed(() => {
  const completed = trainingStore.jobs?.find((j) => j.status === 'completed')
  return completed?.unique_id || null
})

const initials = computed(() => {
  const name = authStore.user?.name || 'U'
  return name.split(' ').map((w) => w[0]).join('').slice(0, 2).toUpperCase()
})

const roleLabel = computed(() => {
  if (authStore.role === 'admin') return 'Admin'
  if (authStore.role === 'employee') return 'Staff'
  return 'Owner'
})

function goToInsights() {
  mobileOpen.value = false
  if (latestJobId.value) {
    router.push({ name: 'predictions', params: { uniqueId: latestJobId.value } })
  }
}

onMounted(() => {
  notifStore.fetchNotifications()
  if (!trainingStore.jobs?.length) {
    trainingStore.fetchHistory().catch(() => {})
  }
})

function handleLogout() {
  authStore.logout()
  router.push({ name: 'login' })
}
</script>

<style scoped>
.rail {
  width: 244px;
  flex-shrink: 0;
  background: var(--bg-subtle);
  border-right: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  position: sticky;
  top: 0;
  height: 100vh;
  z-index: 90;
  user-select: none;
}

.rail-head {
  height: 58px;
  padding: 0 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.brand-btn {
  border: 0;
  background: transparent;
  padding: 4px;
  cursor: pointer;
  border-radius: var(--radius-sm);
}

.rail-cmd-wrap {
  padding: 2px 12px 10px;
}

.rail-cmd-btn {
  width: 100%;
  height: 34px;
  padding: 0 10px;
  border-radius: 8px;
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink-3);
  font-size: 12.5px;
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}

.rail-cmd-btn:hover {
  border-color: var(--hairline-strong);
  color: var(--ink-2);
}

.rail-cmd-btn kbd {
  margin-left: auto;
  font-size: 10.5px;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-3);
}

.mobile-menu-btn {
  display: none;
  border: 1px solid var(--hairline);
  background: var(--surface);
  border-radius: 7px;
  padding: 6px;
  color: var(--ink);
  cursor: pointer;
}

.rail-nav {
  flex: 1;
  overflow-y: auto;
  padding: 8px 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.rail-section {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.rail-section-label {
  font-size: 10.5px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ink-4);
  padding: 0 10px 5px;
}

.rail-link {
  width: 100%;
  border: 1px solid transparent;
  background: transparent;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  color: var(--ink-2);
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  cursor: pointer;
  transition: all 0.14s ease;
  text-align: left;
}

.rail-link:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.rail-link.router-link-active {
  background: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--ink);
  font-weight: 600;
}

.rail-link.router-link-active .rail-icon {
  color: var(--brand);
}

.rail-icon {
  color: var(--ink-3);
  flex-shrink: 0;
}

.live-dot {
  margin-left: auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand);
  box-shadow: 0 0 8px var(--brand);
}

.rail-foot {
  padding: 10px;
  border-top: 1px solid var(--hairline);
}

.profile-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 6px 8px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--hairline);
}

.profile-avatar,
.profile-initials {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  flex-shrink: 0;
}

.profile-initials {
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  font-size: 10.5px;
  font-weight: 700;
  display: grid;
  place-items: center;
}

.profile-meta {
  flex: 1;
  min-width: 0;
}

.profile-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.profile-email {
  font-size: 10.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.signout-icon-btn {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  padding: 5px;
  border-radius: 6px;
  cursor: pointer;
  display: grid;
  place-items: center;
}

.signout-icon-btn:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.mobile-signout {
  display: none;
}

@media (max-width: 960px) {
  .rail {
    width: 100%;
    height: auto;
    border-right: 0;
    border-bottom: 1px solid var(--hairline);
  }
  .rail-cmd-wrap {
    display: none;
  }
  .mobile-menu-btn {
    display: inline-flex;
  }
  .rail-nav {
    display: none;
    background: var(--surface);
    border-top: 1px solid var(--hairline);
  }
  .rail-nav.open {
    display: flex;
  }
  .rail-foot {
    display: none;
  }
  .mobile-signout {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-top: 10px;
    border-top: 1px solid var(--hairline);
  }
  .mobile-user-name {
    font-size: 12.5px;
    font-weight: 600;
  }
}
</style>
