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
        as="div"
        class="auth-box pi-surface"
        :initial="{ opacity: 0, y: 16, scale: 0.98 }"
        :animate="{ opacity: 1, y: 0, scale: 1 }"
        :transition="{ duration: 0.32, ease: 'easeOut' }"
      >
        <!-- Verifying Token -->
        <div v-if="verifying" class="verify-state">
          <div class="pulse-ring"></div>
          <p>Verifying your reset link…</p>
        </div>

        <!-- Invalid / Expired Token -->
        <template v-else-if="!tokenValid">
          <div class="invalid-icon">
            <AlertCircle :size="24" />
          </div>
          <div class="box-head" style="text-align: center">
            <h1>Reset link unavailable</h1>
            <p>{{ tokenError || 'This password reset link is invalid, expired, or has already been used.' }}</p>
          </div>
          <button class="f-submit" type="button" @click="router.push({ name: 'forgot-password' })">
            Request a New Reset Link
          </button>
          <p class="box-foot">
            <RouterLink :to="{ name: 'login' }">Back to Sign In</RouterLink>
          </p>
        </template>

        <!-- Valid Token -> Choose New Password -->
        <form v-else @submit.prevent="submit">
          <div class="key-icon">
            <ShieldCheck :size="20" />
          </div>
          <div class="box-head">
            <h1>Choose a new password</h1>
            <p>
              Setting a new password for <strong class="pi-mono" style="color: var(--ink)">{{ maskedEmail }}</strong>.
            </p>
          </div>

          <div v-if="error" class="pi-banner danger" role="alert" style="margin-bottom: 16px">
            <span>{{ error }}</span>
          </div>

          <label class="f-label">
            <span>New password <span class="pi-req" aria-hidden="true">*</span></span>
            <div class="pw-wrap">
              <input
                v-model="newPassword"
                :type="showPw ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="At least 8 characters"
                required
                minlength="8"
                maxlength="128"
              />
              <button type="button" class="eye-btn" :aria-label="showPw ? 'Hide password' : 'Show password'" @click="showPw = !showPw">
                <EyeOff v-if="showPw" :size="15" />
                <Eye v-else :size="15" />
              </button>
            </div>
          </label>

          <!-- Password Strength Meter -->
          <div class="strength-row">
            <div class="strength-bars">
              <span
                v-for="n in 4"
                :key="n"
                class="s-bar"
                :class="n <= strengthScore ? strengthMeta.cls : ''"
              ></span>
            </div>
            <span class="strength-lbl" :class="strengthMeta.cls">{{ strengthMeta.label }}</span>
          </div>

          <label class="f-label">
            <span>Confirm new password <span class="pi-req" aria-hidden="true">*</span></span>
            <div class="pw-wrap">
              <input
                v-model="confirmPassword"
                :type="showConfirmPw ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="Re-enter new password"
                required
                minlength="8"
                maxlength="128"
              />
              <button type="button" class="eye-btn" :aria-label="showConfirmPw ? 'Hide password' : 'Show password'" @click="showConfirmPw = !showConfirmPw">
                <EyeOff v-if="showConfirmPw" :size="15" />
                <Eye v-else :size="15" />
              </button>
            </div>
          </label>

          <button class="f-submit" type="submit" :disabled="loading">
            {{ loading ? 'Updating password…' : 'Save Password & Sign In' }}
          </button>
        </form>
      </Motion>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { AlertCircle, Eye, EyeOff, Moon, ShieldCheck, Sun } from 'lucide-vue-next'
import { toast } from 'vue-sonner'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import YuktiLogo from '@/components/YuktiLogo.vue'
import api from '@/services/api'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const uiStore = useUiStore()

const token = computed(() => (typeof route.query.token === 'string' ? route.query.token : ''))
const verifying = ref(true)
const tokenValid = ref(false)
const tokenError = ref('')
const maskedEmail = ref('')

const newPassword = ref('')
const confirmPassword = ref('')
const showPw = ref(false)
const showConfirmPw = ref(false)
const loading = ref(false)
const error = ref('')

const strengthScore = computed(() => {
  const p = newPassword.value
  if (!p) return 0
  let s = 0
  if (p.length >= 8) s++
  if (p.length >= 12) s++
  if (/[A-Z]/.test(p) && /[a-z]/.test(p)) s++
  if (/\d/.test(p) || /[^A-Za-z0-9]/.test(p)) s++
  return Math.max(1, s)
})

const strengthMeta = computed(() => {
  const s = strengthScore.value
  if (s === 0) return { label: 'Min. 8 chars', cls: '' }
  if (s === 1) return { label: 'Weak', cls: 'weak' }
  if (s === 2) return { label: 'Fair', cls: 'fair' }
  if (s === 3) return { label: 'Good', cls: 'good' }
  return { label: 'Strong', cls: 'strong' }
})

onMounted(async () => {
  if (!token.value) {
    verifying.value = false
    tokenValid.value = false
    tokenError.value = 'No password reset token was provided in the URL.'
    return
  }
  try {
    const res = await api.get('/auth/reset-password/verify', { params: { token: token.value } })
    tokenValid.value = Boolean(res.data?.valid)
    maskedEmail.value = res.data?.email || ''
  } catch (err) {
    tokenValid.value = false
    tokenError.value = err.response?.data?.detail || 'This password reset link is invalid or has expired.'
  } finally {
    verifying.value = false
  }
})

async function submit() {
  error.value = ''
  if (newPassword.value.length < 8) {
    error.value = 'Password must contain at least 8 characters.'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    error.value = 'Passwords do not match.'
    return
  }
  loading.value = true
  try {
    await api.post('/auth/reset-password', {
      token: token.value,
      new_password: newPassword.value,
    })
    await authStore.fetchUser()
    toast.success('Password updated — welcome back!')
    router.push({ name: 'dashboard' })
  } catch (err) {
    error.value = err.response?.data?.detail || 'Could not reset password. Please request a new link.'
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
.auth-box { width: min(100%, 420px); padding: 34px; border-radius: var(--radius-lg); border: 1px solid var(--hairline-strong); box-shadow: var(--shadow-lg); }

.verify-state {
  padding: 28px 0;
  text-align: center;
  color: var(--ink-3);
  font-size: 13px;
}

.pulse-ring {
  width: 34px;
  height: 34px;
  border: 3px solid var(--hairline-strong);
  border-top-color: var(--brand);
  border-radius: 50%;
  animation: spin 0.9s linear infinite;
  margin: 0 auto 14px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.key-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  margin-bottom: 16px;
}

.invalid-icon {
  width: 50px;
  height: 50px;
  border-radius: 14px;
  background: var(--danger-soft);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  display: grid;
  place-items: center;
  margin: 0 auto 16px;
}

.box-head { margin-bottom: 20px; }
.box-head h1 { font-size: 23px; font-weight: 800; letter-spacing: -0.03em; }
.box-head p { margin-top: 6px; font-size: 13px; color: var(--ink-3); line-height: 1.55; }

.f-label { display: block; margin-bottom: 12px; }
.f-label span { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: var(--ink-2); }
.f-label input { width: 100%; height: 40px; border: 1px solid var(--hairline-strong); border-radius: 9px; padding: 0 12px; color: var(--ink); background: var(--bg-subtle); font: inherit; font-size: 13.5px; outline: none; transition: border-color 0.14s, box-shadow 0.14s; }
.f-label input:focus { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-ring); }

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
.eye-btn:hover { color: var(--ink); }

.strength-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: -4px 0 14px;
}

.strength-bars {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 5px;
  flex: 1;
}

.s-bar {
  height: 4px;
  border-radius: 999px;
  background: var(--hairline-strong);
  transition: background 0.2s ease;
}

.s-bar.weak { background: var(--danger); }
.s-bar.fair { background: var(--warn); }
.s-bar.good { background: var(--info); }
.s-bar.strong { background: var(--brand); }

.strength-lbl {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-3);
  min-width: 68px;
  text-align: right;
}

.strength-lbl.weak { color: var(--danger); }
.strength-lbl.fair { color: var(--warn); }
.strength-lbl.good { color: var(--info); }
.strength-lbl.strong { color: var(--brand); }

.f-submit { width: 100%; height: 42px; margin-top: 8px; border: 1px solid var(--brand); border-radius: 9px; background: var(--brand-solid); color: #ffffff; font-size: 13.5px; font-weight: 650; cursor: pointer; box-shadow: 0 4px 16px rgba(16, 185, 129, 0.22); transition: background 0.14s; }
.f-submit:hover:not(:disabled) { background: var(--brand); }
.f-submit:disabled { opacity: 0.65; cursor: wait; }

.box-foot { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--hairline); text-align: center; font-size: 12.5px; color: var(--ink-3); }
.box-foot a { font-weight: 600; color: var(--brand); }
</style>
