<template>
  <div class="auth-screen pi-backdrop">
    <header class="auth-top">
      <RouterLink class="brand-link" :to="{ name: 'home' }">
        <YuktiLogo />
      </RouterLink>
      <div class="auth-top-right">
        <button class="theme-chip" type="button" aria-label="Toggle theme" @click="uiStore.toggleTheme()">
          <Sun v-if="uiStore.isDark" :size="15" />
          <Moon v-else :size="15" />
        </button>
        <RouterLink class="top-switch" :to="{ name: 'login' }">Sign in →</RouterLink>
      </div>
    </header>

    <main class="auth-center">
      <Motion
        as="section"
        class="auth-box pi-surface"
        :initial="{ opacity: 0, y: 16, scale: 0.98 }"
        :animate="{ opacity: 1, y: 0, scale: 1 }"
        :transition="{ duration: 0.32, ease: 'easeOut' }"
      >
        <div class="box-head">
          <h1>Create your Yukti workspace</h1>
          <p>Set up an owner account to manage catalog pricing, stock alerts, and staff access.</p>
        </div>

        <div v-if="error" class="pi-banner danger" role="alert" style="margin-bottom: 16px">
          <span>{{ error }}</span>
        </div>
        <div v-else-if="!registrationEnabled" class="pi-banner warn" role="status" style="margin-bottom: 16px">
          <span>Self-serve sign-up is disabled. Ask an administrator or your business owner for an account.</span>
        </div>

        <form @submit.prevent="submit">
          <label class="f-label">
            <span>Full name / Business name <span class="pi-req" aria-hidden="true">*</span></span>
            <input v-model.trim="form.name" type="text" autocomplete="name" placeholder="Aarav Sharma" required minlength="2" maxlength="100" :disabled="!registrationEnabled" />
          </label>

          <label class="f-label">
            <span>Work email <span class="pi-req" aria-hidden="true">*</span></span>
            <input v-model.trim="form.email" type="email" autocomplete="email" placeholder="you@company.com" required :disabled="!registrationEnabled" />
          </label>

          <label class="f-label">
            <span>Mobile number <em class="opt-tag">(optional)</em></span>
            <div class="phone-wrap">
              <span class="phone-prefix pi-mono">+91</span>
              <input
                v-model.trim="form.phone"
                type="tel"
                autocomplete="tel"
                placeholder="98765 43210"
                maxlength="20"
                :disabled="!registrationEnabled"
              />
            </div>
          </label>

          <label class="f-label">
            <span>Password <span class="pi-req" aria-hidden="true">*</span></span>
            <div class="pw-wrap">
              <input
                v-model="form.password"
                :type="showPw ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="At least 8 characters"
                required
                minlength="8"
                maxlength="128"
                :disabled="!registrationEnabled"
              />
              <button
                type="button"
                class="eye-btn"
                :disabled="!registrationEnabled"
                :aria-label="showPw ? 'Hide password' : 'Show password'"
                @click="showPw = !showPw"
              >
                <EyeOff v-if="showPw" :size="15" />
                <Eye v-else :size="15" />
              </button>
            </div>
          </label>

          <label class="f-label">
            <span>Confirm password <span class="pi-req" aria-hidden="true">*</span></span>
            <div class="pw-wrap">
              <input
                v-model="confirmPassword"
                :type="showConfirmPw ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="Re-enter password"
                required
                minlength="8"
                maxlength="128"
                :disabled="!registrationEnabled"
              />
              <button
                type="button"
                class="eye-btn"
                :disabled="!registrationEnabled"
                :aria-label="showConfirmPw ? 'Hide password' : 'Show password'"
                @click="showConfirmPw = !showConfirmPw"
              >
                <EyeOff v-if="showConfirmPw" :size="15" />
                <Eye v-else :size="15" />
              </button>
            </div>
          </label>

          <button class="f-submit" type="submit" :disabled="loading || !registrationEnabled">
            {{ loading ? 'Creating workspace…' : 'Create Workspace' }}
          </button>
        </form>

        <p class="box-foot">
          Already have an account? <RouterLink :to="{ name: 'login' }">Sign in</RouterLink>
        </p>
      </Motion>
    </main>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { Eye, EyeOff, Moon, Sun } from 'lucide-vue-next'
import { toast } from 'vue-sonner'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import YuktiLogo from '@/components/YuktiLogo.vue'
import api from '@/services/api'

const router = useRouter()
const authStore = useAuthStore()
const uiStore = useUiStore()
const form = reactive({ name: '', email: '', phone: '', password: '' })
const confirmPassword = ref('')
const showPw = ref(false)
const showConfirmPw = ref(false)
const registrationEnabled = ref(false)
const loading = ref(false)
const error = ref('')

onMounted(async () => {
  try {
    registrationEnabled.value = (await api.get('/auth/setup-status')).data.registration_enabled
  } catch {
    error.value = 'The service is unavailable. Please try again shortly.'
  }
})

function extractErrorDetail(err) {
  const detail = err.response?.data?.detail
  if (Array.isArray(detail) && detail.length) {
    return detail[0]?.msg?.replace(/^Value error,\s*/i, '') || 'Please check your input.'
  }
  return detail || err.message || 'Account creation could not be completed. Please try again.'
}

async function submit() {
  error.value = ''
  if (form.password !== confirmPassword.value) {
    error.value = 'Passwords do not match.'
    return
  }
  loading.value = true
  try {
    await api.post('/auth/register', {
      name: form.name,
      email: form.email,
      phone: form.phone || null,
      password: form.password,
    })
    await authStore.fetchUser()
    if (!authStore.isAuthenticated) throw new Error('Session could not be established.')
    toast.success('Workspace created! Welcome to Yukti.')
    router.push({ name: 'dashboard' })
  } catch (err) {
    error.value = extractErrorDetail(err)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.auth-screen { min-height: 100vh; display: flex; flex-direction: column; }
.auth-top { max-width: 1140px; width: 100%; margin: 0 auto; height: 64px; padding: 0 24px; display: flex; align-items: center; justify-content: space-between; }
.brand-link { display: inline-flex; align-items: center; }
.auth-top-right { display: flex; align-items: center; gap: 12px; }
.theme-chip { width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--hairline); background: var(--surface); color: var(--ink-2); display: grid; place-items: center; cursor: pointer; }
.top-switch { font-size: 13px; font-weight: 550; color: var(--ink-2); }
.top-switch:hover { color: var(--ink); }
.auth-center { flex: 1; display: grid; place-items: center; padding: 24px; }
.auth-box { width: min(100%, 425px); padding: 34px; border-radius: var(--radius-lg); border: 1px solid var(--hairline-strong); box-shadow: var(--shadow-lg); }
.box-head { margin-bottom: 22px; }
.box-head h1 { font-size: 23px; font-weight: 800; letter-spacing: -0.03em; }
.box-head p { margin-top: 5px; font-size: 13px; color: var(--ink-3); }
.f-label { display: block; margin-bottom: 13px; }
.f-label span { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: var(--ink-2); }
.opt-tag { font-style: normal; font-weight: 450; color: var(--ink-3); }
.f-label input { width: 100%; height: 40px; border: 1px solid var(--hairline-strong); border-radius: 9px; padding: 0 12px; color: var(--ink); background: var(--bg-subtle); font: inherit; font-size: 13.5px; outline: none; transition: border-color 0.14s, box-shadow 0.14s; }
.f-label input:focus { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-ring); }
.f-label input:disabled { opacity: 0.55; cursor: not-allowed; }
.phone-wrap { position: relative; display: flex; align-items: center; }
.phone-prefix {
  position: absolute;
  left: 11px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-3);
  pointer-events: none;
  margin-bottom: 0 !important;
}
.phone-wrap input { padding-left: 42px; }
.pw-wrap { position: relative; }
.pw-wrap input { padding-right: 38px; }
.eye-btn {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  width: 28px;
  height: 28px;
  border: 0;
  background: transparent;
  color: var(--ink-3);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.eye-btn:hover:not(:disabled) { color: var(--ink); }
.eye-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.f-submit { width: 100%; height: 42px; margin-top: 8px; border: 1px solid var(--brand); border-radius: 9px; background: var(--brand-solid); color: #ffffff; font-size: 13.5px; font-weight: 650; cursor: pointer; box-shadow: 0 4px 16px rgba(16, 185, 129, 0.22); transition: background 0.14s; }
.f-submit:hover:not(:disabled) { background: var(--brand); }
.f-submit:disabled { opacity: 0.55; cursor: not-allowed; }
.box-foot { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--hairline); text-align: center; font-size: 12.5px; color: var(--ink-3); }
.box-foot a { font-weight: 600; color: var(--brand); }
</style>
