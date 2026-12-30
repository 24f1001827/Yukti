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
        <div style="display: flex; flex-direction: column; gap: 2px">
          <span class="mobile-user-name">{{ authStore.user?.name }}</span>
          <span v-if="authStore.user?.phone" class="pi-mono" style="font-size: 11px; color: var(--ink-3)">
            {{ authStore.user.phone }}
          </span>
        </div>
        <div style="display: flex; gap: 8px">
          <n-button v-if="authStore.canManage" size="small" secondary @click="openProfileModal">
            Profile
          </n-button>
          <n-button size="small" @click="handleLogout">Sign out</n-button>
        </div>
      </div>
    </nav>

    <div class="rail-foot">
      <div class="profile-row" :class="{ editable: authStore.canManage }">
        <div
          class="profile-click-zone"
          :role="authStore.canManage ? 'button' : undefined"
          :tabindex="authStore.canManage ? 0 : undefined"
          :title="authStore.canManage ? 'Edit profile & password' : undefined"
          @click="authStore.canManage && openProfileModal()"
          @keydown.enter="authStore.canManage && openProfileModal()"
        >
          <img v-if="authStore.user?.profile_picture" :src="authStore.user.profile_picture" class="profile-avatar" alt="" />
          <div v-else class="profile-initials">{{ initials }}</div>
          <div class="profile-meta">
            <div class="profile-name-row">
              <p class="profile-name">{{ authStore.user?.name || 'Account' }}</p>
              <Pencil v-if="authStore.canManage" :size="11" class="profile-edit-ico" />
            </div>
            <p class="profile-email">{{ authStore.user?.phone || authStore.user?.email }}</p>
          </div>
        </div>
        <button class="signout-icon-btn" title="Sign out" aria-label="Sign out" @click="handleLogout">
          <LogOut :size="15" />
        </button>
      </div>
    </div>

    <!-- Owner / Admin Account & Profile Settings Modal -->
    <n-modal
      v-if="authStore.canManage"
      v-model:show="showProfileModal"
      preset="card"
      title="Account &amp; Profile Settings"
      style="width: 460px; max-width: calc(100vw - 24px)"
    >
      <div class="prof-modal-body">
        <div class="acct-id-strip">
          <div>
            <span class="acct-kicker">SIGNED IN AS</span>
            <strong class="acct-email pi-mono">{{ authStore.user?.email }}</strong>
          </div>
          <n-tag type="success" size="small" round>{{ roleLabel }}</n-tag>
        </div>

        <!-- Section 1: Display Name & Mobile Number -->
        <div class="prof-section">
          <h4 class="prof-heading">Profile Details</h4>
          <div class="prof-field">
            <label>Name / Business Display Name <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="profileForm.name" placeholder="e.g. Aarav Sharma" maxlength="100" />
          </div>
          <div class="prof-field">
            <label>Mobile Number <span style="font-weight: 450; color: var(--ink-3)">(optional)</span></label>
            <n-input v-model:value="profileForm.phone" placeholder="e.g. +91 98765 43210" maxlength="24" />
          </div>
          <div class="prof-actions">
            <n-button
              type="primary"
              size="small"
              :loading="savingProfile"
              :disabled="!profileForm.name?.trim()"
              @click="saveProfile"
            >
              Save Profile
            </n-button>
          </div>
        </div>

        <n-divider style="margin: 14px 0" />

        <!-- Section 2: Change Password -->
        <div class="prof-section">
          <h4 class="prof-heading">Change Password</h4>
          <div class="prof-field">
            <label>Current Password <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input
              v-model:value="pwForm.current_password"
              type="password"
              show-password-on="click"
              placeholder="Enter current password"
            />
          </div>
          <div class="prof-field">
            <label>New Password (min. 8 characters) <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input
              v-model:value="pwForm.new_password"
              type="password"
              show-password-on="click"
              placeholder="Choose new password"
            />
          </div>
          <div class="prof-field">
            <label>Confirm New Password <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input
              v-model:value="pwForm.confirm_password"
              type="password"
              show-password-on="click"
              placeholder="Re-enter new password"
            />
          </div>
          <div class="prof-actions">
            <n-button
              secondary
              type="primary"
              size="small"
              :loading="savingPw"
              :disabled="!pwForm.current_password || !pwForm.new_password"
              @click="savePassword"
            >
              Update Password
            </n-button>
          </div>
        </div>
      </div>
    </n-modal>
  </aside>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toast } from 'vue-sonner'
import {
  Boxes,
  Compass,
  FileSpreadsheet,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Pencil,
  Search,
  ShieldCheck,
  ShoppingBag,
  TrendingUp,
  Users,
} from 'lucide-vue-next'
import { NButton, NDivider, NInput, NModal, NTag } from 'naive-ui'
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

const showProfileModal = ref(false)
const savingProfile = ref(false)
const savingPw = ref(false)
const profileForm = reactive({ name: '', phone: '' })
const pwForm = reactive({ current_password: '', new_password: '', confirm_password: '' })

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

function extractErr(err, fallback) {
  const detail = err?.response?.data?.detail
  if (Array.isArray(detail) && detail.length) {
    return detail[0]?.msg?.replace(/^Value error,\s*/i, '') || fallback
  }
  return detail || fallback
}

function openProfileModal() {
  if (!authStore.canManage) return
  mobileOpen.value = false
  profileForm.name = authStore.user?.name || ''
  profileForm.phone = authStore.user?.phone || ''
  pwForm.current_password = ''
  pwForm.new_password = ''
  pwForm.confirm_password = ''
  showProfileModal.value = true
}

async function saveProfile() {
  if (!profileForm.name.trim()) return
  savingProfile.value = true
  try {
    const updated = await authStore.updateProfile({
      name: profileForm.name.trim(),
      phone: profileForm.phone?.trim() || null,
    })
    profileForm.name = updated.name
    profileForm.phone = updated.phone || ''
    toast.success('Profile updated')
  } catch (err) {
    toast.error(extractErr(err, 'Could not update profile'))
  } finally {
    savingProfile.value = false
  }
}

async function savePassword() {
  if (pwForm.new_password.length < 8) {
    toast.error('New password must be at least 8 characters')
    return
  }
  if (pwForm.new_password !== pwForm.confirm_password) {
    toast.error('New passwords do not match')
    return
  }
  savingPw.value = true
  try {
    await authStore.changePassword({
      current_password: pwForm.current_password,
      new_password: pwForm.new_password,
    })
    pwForm.current_password = ''
    pwForm.new_password = ''
    pwForm.confirm_password = ''
    toast.success('Password updated')
  } catch (err) {
    toast.error(extractErr(err, 'Could not update password'))
  } finally {
    savingPw.value = false
  }
}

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
  gap: 6px;
  padding: 6px 8px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  transition: border-color 0.15s;
}

.profile-row.editable:hover {
  border-color: var(--brand-border);
}

.profile-click-zone {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 9px;
}

.profile-row.editable .profile-click-zone {
  cursor: pointer;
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

.profile-name-row {
  display: flex;
  align-items: center;
  gap: 5px;
}

.profile-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.profile-edit-ico {
  color: var(--ink-4);
  flex-shrink: 0;
  opacity: 0;
  transition: opacity 0.14s, color 0.14s;
}

.profile-row.editable:hover .profile-edit-ico {
  opacity: 1;
  color: var(--brand);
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

/* Profile Modal */
.prof-modal-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.acct-id-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 13px;
  border-radius: 10px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  margin-bottom: 12px;
}

.acct-kicker {
  display: block;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.07em;
  color: var(--ink-3);
}

.acct-email {
  font-size: 12.5px;
  color: var(--ink);
}

.prof-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.prof-heading {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
}

.prof-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.prof-field label {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-2);
}

.prof-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 2px;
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
