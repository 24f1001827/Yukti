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
        <RouterLink class="top-switch" :to="{ name: 'register' }">Create account →</RouterLink>
      </div>
    </header>

    <main class="auth-center">
      <Motion
        as="form"
        class="auth-box pi-surface"
        :initial="{ opacity: 0, y: 16, scale: 0.98 }"
        :animate="{ opacity: 1, y: 0, scale: 1 }"
        :transition="{ duration: 0.32, ease: 'easeOut' }"
        @submit.prevent="submit"
      >
        <div class="box-head">
          <h1>Sign in to Yukti</h1>
          <p>Enter your credentials to open your pricing &amp; inventory workspace.</p>
        </div>

        <div v-if="error" class="pi-banner danger" role="alert" style="margin-bottom: 16px">
          <span>{{ error }}</span>
        </div>

        <label class="f-label">
          <span>Work email <span class="pi-req" aria-hidden="true">*</span></span>
          <input v-model.trim="form.email" type="email" autocomplete="email" placeholder="you@company.com" required />
        </label>

        <label class="f-label">
          <div class="f-label-row">
            <span>Password <span class="pi-req" aria-hidden="true">*</span></span>
            <RouterLink
              class="forgot-link"
              :to="{ name: 'forgot-password', query: form.email ? { email: form.email } : undefined }"
            >
              Forgot password?
            </RouterLink>
          </div>
          <div class="pw-wrap">
            <input
              v-model="form.password"
              :type="showPw ? 'text' : 'password'"
              autocomplete="current-password"
              placeholder="••••••••"
              required
              minlength="8"
              maxlength="128"
            />
            <button
              type="button"
              class="eye-btn"
              :aria-label="showPw ? 'Hide password' : 'Show password'"
              @click="showPw = !showPw"
            >
              <EyeOff v-if="showPw" :size="15" />
              <Eye v-else :size="15" />
            </button>
          </div>
        </label>

        <button class="f-submit" type="submit" :disabled="loading">
          {{ loading ? 'Signing in…' : 'Continue to Workspace' }}
        </button>

        <p class="box-foot">
          New to Yukti? <RouterLink :to="{ name: 'register' }">Set up an owner account</RouterLink>
        </p>
      </Motion>
    </main>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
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
const loading = ref(false)
const showPw = ref(false)
const error = ref('')
const form = reactive({ email: '', password: '' })

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await api.post('/auth/login', form)
    await authStore.fetchUser()
    if (!authStore.isAuthenticated) throw new Error('Session could not be established.')
    toast.success(`Welcome back, ${authStore.user?.name?.split(' ')[0] || 'there'}`)
    router.push({ name: 'dashboard' })
  } catch (err) {
    error.value = err.response?.data?.detail || err.message || 'Sign-in could not be completed. Please try again.'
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
.auth-box { width: min(100%, 410px); padding: 34px; border-radius: var(--radius-lg); border: 1px solid var(--hairline-strong); box-shadow: var(--shadow-lg); }
.box-head { margin-bottom: 22px; }
.box-head h1 { font-size: 23px; font-weight: 800; letter-spacing: -0.03em; }
.box-head p { margin-top: 5px; font-size: 13px; color: var(--ink-3); }
.f-label { display: block; margin-bottom: 14px; }
.f-label span { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: var(--ink-2); }
.f-label-row { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.f-label-row span { margin-bottom: 0; }
.forgot-link { font-size: 12px; font-weight: 600; color: var(--brand); }
.forgot-link:hover { text-decoration: underline; }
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
.f-submit { width: 100%; height: 42px; margin-top: 8px; border: 1px solid var(--brand); border-radius: 9px; background: var(--brand-solid); color: #ffffff; font-size: 13.5px; font-weight: 650; cursor: pointer; box-shadow: 0 4px 16px rgba(16, 185, 129, 0.22); transition: background 0.14s; }
.f-submit:hover:not(:disabled) { background: var(--brand); }
.f-submit:disabled { opacity: 0.65; cursor: wait; }
.box-foot { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--hairline); text-align: center; font-size: 12.5px; color: var(--ink-3); }
.box-foot a { font-weight: 600; color: var(--brand); }
</style>
