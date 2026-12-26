<template>
  <Teleport to="body">
    <div v-if="showAssistant" class="yukti-assistant-root">
      <!-- Floating Popover Chat Window -->
      <Transition name="assistant-pop">
        <aside
          v-if="uiStore.advisorOpen"
          class="assistant-window"
          :class="{ expanded: isExpanded }"
          role="dialog"
          aria-label="Yukti AI Assistant"
        >
          <header class="win-head">
            <div class="win-brand">
              <div class="orb-avatar">
                <Sparkles :size="15" />
                <span class="live-ping"></span>
              </div>
              <div>
                <div class="win-title-row">
                  <strong>Yukti AI</strong>
                  <span class="stream-badge pi-mono">LIVE STREAM</span>
                </div>
                <span class="win-sub">
                  {{ latestJobId ? 'Sales, stock, root-cause &amp; price intelligence' : 'Live sales, root-cause &amp; stock analyst' }}
                </span>
              </div>
            </div>

            <div class="win-controls">
              <button
                v-if="messages.length > 0"
                class="win-icon-btn"
                title="Clear conversation"
                aria-label="Clear conversation"
                @click="resetConversation"
              >
                <RotateCcw :size="14" />
              </button>
              <button
                class="win-icon-btn hide-mobile"
                :title="isExpanded ? 'Compact width' : 'Expand window'"
                aria-label="Toggle window size"
                @click="isExpanded = !isExpanded"
              >
                <Minimize2 v-if="isExpanded" :size="14" />
                <Maximize2 v-else :size="14" />
              </button>
              <button
                class="win-icon-btn"
                title="Minimize (⌘J)"
                aria-label="Close assistant"
                @click="uiStore.advisorOpen = false"
              >
                <X :size="16" />
              </button>
            </div>
          </header>

          <div ref="msgBox" class="win-messages">
            <div v-if="messages.length === 0" class="win-welcome">
              <div class="welcome-hero">
                <div class="welcome-orb"><Sparkles :size="18" /></div>
                <div>
                  <strong>Ask anything about your business</strong>
                  <p>Yukti queries your live orders, catalog, stock runway, and price curves in real time.</p>
                </div>
              </div>

              <p class="welcome-kicker">Quick investigations</p>
              <button
                v-for="s in prompts"
                :key="s"
                class="prompt-card"
                @click="askPrompt(s)"
              >
                <span>{{ s }}</span>
                <ArrowUpRight :size="14" class="prompt-arrow" />
              </button>
            </div>

            <div v-for="(msg, i) in messages" :key="i" class="msg-row" :class="msg.role">
              <div class="msg-bubble" :class="{ streaming: msg.streaming }">
                <div v-if="msg.statusStep && msg.streaming" class="status-step-pill">
                  <span class="step-spinner"></span>
                  <span>{{ msg.statusStep }}</span>
                </div>

                <div v-if="msg.content" class="msg-text">
                  <span>{{ msg.content }}</span><span v-if="msg.streaming" class="stream-cursor">▍</span>
                </div>

                <div v-if="msg.charts && msg.charts.length" class="msg-charts">
                  <div v-for="(chart, ci) in msg.charts" :key="ci" class="msg-chart-card">
                    <p class="msg-chart-title">{{ chart.title }}</p>
                    <YuktiChart :option="buildInlineChartOption(chart)" height="165px" />
                  </div>
                </div>

                <div v-if="msg.proposals && msg.proposals.length" class="msg-proposals">
                  <div v-for="prop in msg.proposals" :key="prop.proposal_id" class="prop-pill">
                    <span>{{ prop.summary }}</span>
                    <n-button
                      v-if="!prop.confirmed && authStore.canManage"
                      size="tiny"
                      type="primary"
                      :loading="prop.confirming"
                      @click="approve(prop)"
                    >
                      Approve
                    </n-button>
                    <span v-else-if="prop.confirmed" class="approved-tag">Approved ✓</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="messages.length > 0 && !loading" class="quick-strip">
            <button
              v-for="s in prompts.slice(0, 2)"
              :key="s"
              class="mini-prompt-chip"
              @click="askPrompt(s)"
            >
              {{ s }}
            </button>
          </div>

          <form class="win-input-bar" @submit.prevent="send">
            <input
              ref="inputEl"
              v-model="draft"
              class="win-input"
              placeholder="Ask Yukti why sales shifted, stock risks, or pricing…"
              :disabled="loading"
            />
            <button type="submit" class="win-send-btn" :disabled="loading || !draft.trim()" aria-label="Send message">
              <Send :size="15" />
            </button>
          </form>
        </aside>
      </Transition>

      <!-- Signature Bottom-Right Floating Assistant Launcher (FAB) -->
      <button
        class="assistant-fab"
        :class="{ open: uiStore.advisorOpen, busy: loading }"
        :aria-label="uiStore.advisorOpen ? 'Minimize Yukti AI Assistant' : 'Open Yukti AI Assistant'"
        @click="uiStore.advisorOpen = !uiStore.advisorOpen"
      >
        <span class="fab-glow"></span>
        <span class="fab-icon">
          <X v-if="uiStore.advisorOpen" :size="19" />
          <Sparkles v-else :size="19" />
        </span>
        <span v-if="!uiStore.advisorOpen" class="fab-label">Ask Yukti</span>
        <kbd v-if="!uiStore.advisorOpen" class="fab-kbd pi-mono">⌘J</kbd>
      </button>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { toast } from 'vue-sonner'
import { ArrowUpRight, Maximize2, Minimize2, RotateCcw, Send, Sparkles, X } from 'lucide-vue-next'
import { NButton } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { useUiStore } from '@/stores/ui'
import YuktiChart from '@/components/YuktiChart.vue'
import api from '@/services/api'

const route = useRoute()
const authStore = useAuthStore()
const trainingStore = useTrainingStore()
const uiStore = useUiStore()

const draft = ref('')
const loading = ref(false)
const isExpanded = ref(false)
const messages = ref([])
const msgBox = ref(null)
const inputEl = ref(null)

const PUBLIC_ROUTES = new Set(['home', 'login', 'register', 'forgot-password', 'reset-password'])
const showAssistant = computed(() => authStore.isAuthenticated && !PUBLIC_ROUTES.has(String(route.name || '')))

const latestJobId = computed(() => {
  const completed = trainingStore.jobs?.find((j) => j.status === 'completed')
  return completed?.unique_id || null
})

const prompts = computed(() =>
  authStore.isEmployee
    ? [
        'Which items are running low on stock?',
        'What were our top selling products recently?',
        'Were there any unusual sales spikes or drops?',
        'Which repeat customers are overdue to reorder?',
      ]
    : [
        'Why did revenue change in our latest period?',
        'Which items risk stocking out before supplier delivery?',
        'Which repeat buyers are overdue to reorder?',
        'What is my total revenue, profit margin, and top products?',
      ]
)

function scrollToBottom() {
  if (msgBox.value) {
    msgBox.value.scrollTop = msgBox.value.scrollHeight
  }
}

watch(
  () => uiStore.advisorOpen,
  async (open) => {
    if (open) {
      if (!trainingStore.jobs?.length && authStore.isAuthenticated) {
        trainingStore.fetchHistory().catch(() => {})
      }
      await nextTick()
      inputEl.value?.focus()
      scrollToBottom()
    }
  }
)

watch(
  () => uiStore.advisorPendingPrompt,
  async (pending) => {
    if (!pending?.text) return
    const { text, autoSend } = pending
    uiStore.clearPendingPrompt()
    draft.value = text
    await nextTick()
    if (autoSend && !loading.value) {
      send()
    } else {
      inputEl.value?.focus()
    }
  },
  { deep: true }
)

function resetConversation() {
  if (loading.value) return
  messages.value = []
}

function askPrompt(text) {
  draft.value = text
  send()
}

function buildInlineChartOption(spec) {
  const isBar = (spec.chart_type || 'bar') === 'bar'
  return {
    grid: { top: 14, right: 10, bottom: 20, left: 8, containLabel: true },
    xAxis: { type: 'category', data: spec.labels || [] },
    yAxis: { type: 'value' },
    series: (spec.datasets || []).map((ds, idx) => ({
      name: ds.label || `Series ${idx + 1}`,
      type: isBar ? 'bar' : 'line',
      smooth: 0.3,
      barMaxWidth: 22,
      data: ds.data || [],
      itemStyle: {
        color: idx === 0 ? '#10b981' : '#6366f1',
        borderRadius: isBar ? [4, 4, 0, 0] : 0,
      },
    })),
  }
}

async function send() {
  if (!draft.value.trim() || loading.value) return
  const q = draft.value.trim()
  const historySnapshot = messages.value
    .filter((m) => m.content)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ role: 'user', content: q })
  draft.value = ''
  loading.value = true

  const assistantMsg = {
    role: 'assistant',
    content: '',
    statusStep: 'Connecting to Yukti intelligence…',
    streaming: true,
    proposals: [],
    charts: [],
  }
  messages.value.push(assistantMsg)
  const msgRef = messages.value[messages.value.length - 1]
  await nextTick()
  scrollToBottom()

  const baseUrl = (api.defaults.baseURL || '').replace(/\/$/, '')
  const streamUrl = `${baseUrl}/intelligence/chat/stream`
  const payload = {
    message: q,
    history: historySnapshot,
    training_job_id: latestJobId.value,
  }

  try {
    const resp = await fetch(streamUrl, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
    })

    if (!resp.ok || !resp.body) {
      throw new Error(`HTTP ${resp.status}`)
    }

    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const rawFrame = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        boundary = buffer.indexOf('\n\n')

        let eventType = 'message'
        const dataLines = []
        for (const line of rawFrame.split('\n')) {
          const clean = line.replace(/\r$/, '')
          if (clean.startsWith('event:')) {
            eventType = clean.slice(6).trim()
          } else if (clean.startsWith('data:')) {
            dataLines.push(clean.slice(5).trim())
          }
        }
        if (!dataLines.length) continue

        let parsed = {}
        try {
          parsed = JSON.parse(dataLines.join('\n'))
        } catch {
          continue
        }

        if (eventType === 'status' && parsed.step) {
          msgRef.statusStep = parsed.step
        } else if (eventType === 'token' && parsed.text) {
          msgRef.content += parsed.text
          msgRef.statusStep = ''
        } else if (eventType === 'artifacts') {
          msgRef.proposals = (parsed.proposals || []).map((p) => ({
            ...p,
            confirmed: false,
            confirming: false,
          }))
          msgRef.charts = parsed.charts || []
        } else if (eventType === 'error' && parsed.message) {
          if (!msgRef.content) msgRef.content = parsed.message
        }
        scrollToBottom()
      }
    }

    if (!msgRef.content) {
      msgRef.content = 'Completed reviewing your workspace data.'
    }
  } catch {
    // Fallback to standard JSON chat if streaming transport is interrupted
    try {
      const res = await api.post('/intelligence/chat', payload)
      msgRef.content = res.data.response
      msgRef.proposals = (res.data.proposals || []).map((p) => ({
        ...p,
        confirmed: false,
        confirming: false,
      }))
      msgRef.charts = res.data.charts || []
    } catch {
      msgRef.content = 'Could not reach Yukti AI right now. Please try again in a moment.'
    }
  } finally {
    msgRef.streaming = false
    msgRef.statusStep = ''
    loading.value = false
    await nextTick()
    scrollToBottom()
  }
}

async function approve(prop) {
  prop.confirming = true
  try {
    const res = await api.post('/predictions/chat/confirm-action', {
      action_type: prop.action_type,
      params: prop.params,
    })
    prop.confirmed = true
    toast.success(res.data?.message || 'Action approved and applied')
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not apply action')
  } finally {
    prop.confirming = false
  }
}
</script>

<style scoped>
.yukti-assistant-root {
  position: fixed;
  right: 24px;
  bottom: 22px;
  z-index: 1850;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  pointer-events: none;
}

.assistant-window,
.assistant-fab {
  pointer-events: auto;
}

/* Signature Floating Launcher Button */
.assistant-fab {
  position: relative;
  height: 50px;
  padding: 0 18px 0 15px;
  border-radius: 999px;
  border: 1px solid rgba(16, 185, 129, 0.45);
  background: linear-gradient(135deg, #059669 0%, #10b981 100%);
  color: #ffffff;
  font-size: 13.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
  display: inline-flex;
  align-items: center;
  gap: 9px;
  cursor: pointer;
  box-shadow:
    0 12px 28px -6px rgba(5, 150, 105, 0.52),
    0 0 0 1px rgba(255, 255, 255, 0.12) inset;
  transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.2s ease, padding 0.2s ease;
  overflow: hidden;
}

.assistant-fab:hover {
  transform: translateY(-2px) scale(1.02);
  box-shadow:
    0 16px 34px -6px rgba(16, 185, 129, 0.65),
    0 0 0 1px rgba(255, 255, 255, 0.2) inset;
}

.assistant-fab.open {
  width: 50px;
  padding: 0;
  justify-content: center;
  background: var(--surface-raised);
  color: var(--ink);
  border-color: var(--hairline-strong);
  box-shadow: var(--shadow-lg);
}

.fab-glow {
  position: absolute;
  inset: -40%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.24) 0%, transparent 65%);
  opacity: 0;
  transition: opacity 0.25s ease;
  pointer-events: none;
}

.assistant-fab:hover .fab-glow {
  opacity: 1;
}

.fab-icon {
  display: grid;
  place-items: center;
}

.fab-kbd {
  font-size: 10px;
  font-weight: 600;
  padding: 2px 5px;
  border-radius: 5px;
  background: rgba(0, 0, 0, 0.22);
  color: rgba(255, 255, 255, 0.92);
}

/* Floating Glassmorphic Chat Window */
.assistant-window {
  margin-bottom: 14px;
  width: min(415px, calc(100vw - 32px));
  height: min(600px, calc(100vh - 108px));
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  border-radius: 18px;
  box-shadow:
    0 24px 60px -12px rgba(0, 0, 0, 0.52),
    0 0 0 1px rgba(16, 185, 129, 0.12);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: width 0.22s cubic-bezier(0.16, 1, 0.3, 1), height 0.22s cubic-bezier(0.16, 1, 0.3, 1);
}

.assistant-window.expanded {
  width: min(580px, calc(100vw - 32px));
  height: min(700px, calc(100vh - 96px));
}

.win-head {
  padding: 13px 15px;
  border-bottom: 1px solid var(--hairline);
  background:
    radial-gradient(ellipse 260px 90px at 12% 0%, var(--brand-soft), transparent 75%),
    var(--surface);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.win-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.orb-avatar {
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.live-ping {
  position: absolute;
  bottom: -2px;
  right: -2px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #10b981;
  border: 2px solid var(--surface);
}

.win-title-row {
  display: flex;
  align-items: center;
  gap: 7px;
}

.win-title-row strong {
  font-size: 13.5px;
  color: var(--ink);
}

.stream-badge {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.06em;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
}

.win-sub {
  display: block;
  font-size: 11px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.win-controls {
  display: flex;
  align-items: center;
  gap: 3px;
}

.win-icon-btn {
  width: 28px;
  height: 28px;
  border: 0;
  background: transparent;
  color: var(--ink-3);
  border-radius: 7px;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.14s, color 0.14s;
}

.win-icon-btn:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.win-messages {
  flex: 1;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.win-welcome {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.welcome-hero {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 12px 13px;
  border-radius: 12px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  margin-bottom: 4px;
}

.welcome-orb {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--brand-soft);
  color: var(--brand);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.welcome-hero strong {
  display: block;
  font-size: 13px;
  color: var(--ink);
  margin-bottom: 2px;
}

.welcome-hero p {
  font-size: 11.5px;
  color: var(--ink-3);
  line-height: 1.45;
}

.welcome-kicker {
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--ink-3);
  margin-top: 4px;
}

.prompt-card {
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  color: var(--ink-2);
  padding: 10px 12px;
  border-radius: 10px;
  font-size: 12.5px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  text-align: left;
  cursor: pointer;
  transition: all 0.14s ease;
}

.prompt-card:hover {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  color: var(--ink);
}

.prompt-arrow {
  flex-shrink: 0;
  color: var(--brand);
}

.msg-row {
  display: flex;
}

.msg-row.user {
  justify-content: flex-end;
}

.msg-bubble {
  max-width: 89%;
  padding: 10px 13px;
  border-radius: 13px;
  font-size: 12.8px;
  line-height: 1.52;
}

.msg-row.user .msg-bubble {
  background: var(--brand-solid);
  color: #ffffff;
  border-bottom-right-radius: 3px;
}

.msg-row.assistant .msg-bubble {
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink);
  border-bottom-left-radius: 3px;
}

.status-step-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  font-weight: 550;
  color: var(--brand);
  padding: 2px 0;
}

.step-spinner {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 2px solid var(--brand-border);
  border-top-color: var(--brand);
  animation: spin 0.75s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.msg-text {
  white-space: pre-wrap;
  word-break: break-word;
}

.stream-cursor {
  display: inline-block;
  margin-left: 2px;
  color: var(--brand);
  animation: blinkCursor 0.85s steps(2, start) infinite;
}

@keyframes blinkCursor {
  to { visibility: hidden; }
}

.msg-charts {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.msg-chart-card {
  padding: 10px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--hairline);
}

.msg-chart-title {
  font-size: 11px;
  font-weight: 650;
  color: var(--ink-2);
  margin-bottom: 4px;
}

.msg-proposals {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.prop-pill {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  font-size: 12px;
  font-weight: 600;
}

.approved-tag {
  color: var(--pos);
  font-size: 11.5px;
}

.quick-strip {
  padding: 7px 12px;
  border-top: 1px solid var(--hairline);
  display: flex;
  gap: 6px;
  overflow-x: auto;
}

.mini-prompt-chip {
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  color: var(--ink-3);
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11px;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.14s, color 0.14s;
}

.mini-prompt-chip:hover {
  border-color: var(--brand-border);
  color: var(--brand);
}

.win-input-bar {
  padding: 10px 12px;
  border-top: 1px solid var(--hairline);
  background: var(--surface);
  display: flex;
  gap: 8px;
}

.win-input {
  flex: 1;
  height: 38px;
  border-radius: 10px;
  border: 1px solid var(--hairline-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  padding: 0 12px;
  font-size: 12.8px;
  outline: none;
  transition: border-color 0.15s;
}

.win-input:focus {
  border-color: var(--brand);
}

.win-send-btn {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  border: 0;
  background: var(--brand-solid);
  color: #ffffff;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: opacity 0.15s, transform 0.15s;
}

.win-send-btn:hover:not(:disabled) {
  transform: translateY(-1px);
}

.win-send-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.assistant-pop-enter-active,
.assistant-pop-leave-active {
  transition: opacity 0.18s ease, transform 0.22s cubic-bezier(0.16, 1, 0.3, 1);
  transform-origin: bottom right;
}

.assistant-pop-enter-from,
.assistant-pop-leave-to {
  opacity: 0;
  transform: translateY(14px) scale(0.95);
}

@media (max-width: 640px) {
  .yukti-assistant-root {
    right: 14px;
    bottom: 14px;
  }
  .fab-label,
  .fab-kbd,
  .hide-mobile {
    display: none;
  }
  .assistant-fab {
    width: 50px;
    padding: 0;
    justify-content: center;
  }
}
</style>
