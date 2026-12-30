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
        <RouterLink class="top-switch" :to="{ name: 'login' }">← Back to sign in</RouterLink>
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
        <!-- Sent Confirmation State -->
        <template v-if="submitted">
          <div class="sent-icon">
            <MailCheck :size="24" />
          </div>
          <div class="box-head" style="text-align: center">
            <h1>Check your inbox</h1>
            <p>
              If an account exists for <strong style="color: var(--ink)">{{ email }}</strong>, we sent a single-use link to reset your password. The link expires in 30 minutes.
            </p>
          </div>

          <div v-if="!smtpConfigured" class="dev-hint">
            <strong>Local server note:</strong> Outbound SMTP is not configured in <code>.env</code> yet — grab your one-time reset link directly from the backend terminal output, or ask your workspace owner to reset your password under <strong>Team Access</strong>.
          </div>

          <button class="f-submit" type="button" @click="router.push({ name: 'login' })">
            Return to Sign In
          </button>

          <p class="box-foot">
            Didn't get it?
            <button type="button" class="link-btn" @click="submitted = false">Try another email</button>
          </p>
        </template>

        <!-- Request Form State -->
        <form v-else @submit.prevent="submit">
          <div class="key-icon">
            <KeyRound :size="20" />
          </div>
          <div class="box-head">
            <h1>Forgot password?</h1>
            <p>Enter your work email and we'll send you a secure 30-minute link to choose a new password.</p>
          </div>

          <div v-if="error" class="pi-banner danger" role="alert" style="margin-bottom: 16px">
            <span>{{ error }}</span>
          </div>

          <label class="f-label">
            <span>Work email <span class="pi-req" aria-hidden="true">*</span></span>
            <input
              v-model.trim="email"
              type="email"
              autocomplete="email"
              placeholder="you@company.com"
              required
            />
          </label>

          <button class="f-submit" type="submit" :disabled="loading">
            {{ loading ? 'Sending reset link…' : 'Send Reset Instructions' }}
          </button>

          <p class="box-foot">
            Remembered your password? <RouterLink :to="{ name: 'login' }">Sign in</RouterLink>
          </p>
        </form>
      </Motion>
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { KeyRound, MailCheck, Moon, Sun } from 'lucide-vue-next'
import { toast } from 'vue-sonner'
import { useUiStore } from '@/stores/ui'
import YuktiLogo from '@/components/YuktiLogo.vue'
import api from '@/services/api'

const route = useRoute()
const router = useRouter()
const uiStore = useUiStore()

const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const loading = ref(false)
const submitted = ref(false)
const smtpConfigured = ref(true)
const error = ref('')

async function submit() {
  error.value = ''
  loading.value = true
  try {
    const res = await api.post('/auth/forgot-password', { email: email.value })
    smtpConfigured.value = res.data?.smtp_configured !== false
    submitted.value = true
    toast.success('Reset instructions processed')
  } catch (err) {
    error.value = err.response?.data?.detail || 'Could not process password reset request. Please try again.'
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

.sent-icon {
  width: 50px;
  height: 50px;
  border-radius: 14px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  margin: 0 auto 16px;
}

.box-head { margin-bottom: 22px; }
.box-head h1 { font-size: 23px; font-weight: 800; letter-spacing: -0.03em; }
.box-head p { margin-top: 6px; font-size: 13px; color: var(--ink-3); line-height: 1.55; }

.dev-hint {
  margin-bottom: 16px;
  padding: 12px 14px;
  border-radius: 9px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline-strong);
  font-size: 12px;
  line-height: 1.55;
  color: var(--ink-2);
}

.dev-hint code {
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface);
  color: var(--brand);
}

.f-label { display: block; margin-bottom: 14px; }
.f-label span { display: block; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: var(--ink-2); }
.f-label input { width: 100%; height: 40px; border: 1px solid var(--hairline-strong); border-radius: 9px; padding: 0 12px; color: var(--ink); background: var(--bg-subtle); font: inherit; font-size: 13.5px; outline: none; transition: border-color 0.14s, box-shadow 0.14s; }
.f-label input:focus { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-ring); }

.f-submit { width: 100%; height: 42px; margin-top: 8px; border: 1px solid var(--brand); border-radius: 9px; background: var(--brand-solid); color: #ffffff; font-size: 13.5px; font-weight: 650; cursor: pointer; box-shadow: 0 4px 16px rgba(16, 185, 129, 0.22); transition: background 0.14s; }
.f-submit:hover:not(:disabled) { background: var(--brand); }
.f-submit:disabled { opacity: 0.65; cursor: wait; }

.box-foot { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--hairline); text-align: center; font-size: 12.5px; color: var(--ink-3); }
.box-foot a, .link-btn { font-weight: 600; color: var(--brand); background: none; border: 0; padding: 0; cursor: pointer; font-size: inherit; }
.link-btn:hover { text-decoration: underline; }
</style>
