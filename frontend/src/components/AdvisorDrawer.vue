<template>
  <Teleport to="body">
    <div v-if="showAssistant" class="yukti-assistant-root" :class="{ docked: sizeMode === 'dock' && uiStore.advisorOpen }">
      <!-- Floating / Wide / Docked Assistant Window -->
      <Transition name="assistant-pop">
        <aside
          v-if="uiStore.advisorOpen"
          class="assistant-window"
          :class="`mode-${sizeMode}`"
          role="dialog"
          aria-label="Yukti AI Assistant"
        >
          <!-- Window Header -->
          <header class="win-head">
            <div class="win-brand">
              <div class="orb-avatar">
                <Sparkles :size="15" />
                <span class="live-ping"></span>
              </div>
              <div class="win-brand-text">
                <div class="win-title-row">
                  <strong>Yukti Analyst</strong>
                  <span class="ctx-badge pi-mono">{{ pageContextLabel }}</span>
                </div>
                <span class="win-sub">
                  {{ latestJobId ? 'Live sales, root-cause, stock &amp; price curves' : 'Live sales, root-cause &amp; stock intelligence' }}
                </span>
              </div>
            </div>

            <div class="win-controls">
              <button
                v-if="messages.length > 0 && !loading"
                class="win-icon-btn"
                title="New conversation"
                aria-label="New conversation"
                @click="resetConversation"
              >
                <RotateCcw :size="14" />
              </button>
              <button
                class="win-icon-btn hide-mobile"
                :title="sizeTooltip"
                aria-label="Cycle window layout"
                @click="cycleSizeMode"
              >
                <PanelRight v-if="sizeMode === 'wide'" :size="14" />
                <Minimize2 v-else-if="sizeMode === 'dock'" :size="14" />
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

          <!-- Conversation Stream -->
          <div ref="msgBox" class="win-messages">
            <!-- Welcome Empty State -->
            <div v-if="messages.length === 0" class="win-welcome">
              <div class="welcome-hero">
                <div class="welcome-orb"><Sparkles :size="18" /></div>
                <div>
                  <strong>Executive Business Analyst</strong>
                  <p>
                    Ask plain-English questions across your orders, revenue drivers, repeat buyers, stock runway, and pricing.
                  </p>
                </div>
              </div>

              <p class="welcome-kicker">Suggested investigations</p>
              <div class="prompt-list">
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
            </div>

            <!-- Message Thread -->
            <template v-for="(msg, i) in messages" :key="i">
              <!-- User Prompt -->
              <div v-if="msg.role === 'user'" class="turn-user">
                <div class="user-card">{{ msg.content }}</div>
              </div>

              <!-- Assistant Editorial Response -->
              <article v-else class="turn-assistant">
                <div class="asst-meta-bar">
                  <div class="asst-identity">
                    <span class="asst-mini-orb"><Sparkles :size="11" /></span>
                    <strong>Yukti</strong>
                  </div>

                  <!-- Live Streaming Status Pill -->
                  <div v-if="msg.streaming && msg.statusStep" class="live-step-pill">
                    <span class="step-spinner"></span>
                    <span>{{ msg.statusStep }}</span>
                  </div>

                  <!-- Completed Collapsible Tool Provenance Chip -->
                  <button
                    v-else-if="msg.steps && msg.steps.length > 0"
                    type="button"
                    class="trace-toggle-btn"
                    @click="msg.showTrace = !msg.showTrace"
                  >
                    <Check :size="11" class="trace-check" />
                    <span>{{ msg.steps.length }} {{ msg.steps.length === 1 ? 'step' : 'steps' }} checked</span>
                    <ChevronDown :size="11" class="trace-chev" :class="{ open: msg.showTrace }" />
                  </button>
                </div>

                <!-- Expandable Tool Audit Trail -->
                <div v-if="msg.showTrace && msg.steps?.length" class="trace-drawer">
                  <div v-for="(st, si) in msg.steps" :key="si" class="trace-step-row">
                    <Check :size="11" class="trace-row-ico" />
                    <span>{{ st.replace(/…$/, '') }}</span>
                  </div>
                </div>

                <!-- Formatted Rich Markdown Content -->
                <div
                  v-if="msg.content"
                  class="yukti-prose"
                  :class="{ 'is-streaming': msg.streaming }"
                  v-html="formatAssistantHtml(msg)"
                ></div>

                <!-- Skeleton Shimmer Before First Token Arrives -->
                <div v-else-if="msg.streaming" class="thinking-skeleton">
                  <div class="sk-line w-85"></div>
                  <div class="sk-line w-60"></div>
                </div>

                <!-- Inline ECharts Visualizations -->
                <div v-if="msg.charts && msg.charts.length" class="msg-charts">
                  <div v-for="(chart, ci) in msg.charts" :key="ci" class="msg-chart-card">
                    <div class="msg-chart-head">
                      <span class="chart-tag pi-mono">CHART</span>
                      <p class="msg-chart-title">{{ chart.title }}</p>
                    </div>
                    <YuktiChart :option="buildInlineChartOption(chart)" height="185px" />
                  </div>
                </div>

                <!-- Structured 1-Click Action Proposals -->
                <div v-if="msg.proposals && msg.proposals.length" class="msg-proposals">
                  <div v-for="prop in msg.proposals" :key="prop.proposal_id" class="prop-card">
                    <div class="prop-info">
                      <span class="prop-kind pi-mono">{{ formatActionKind(prop.action_type) }}</span>
                      <p class="prop-summary">{{ prop.summary }}</p>
                    </div>
                    <n-button
                      v-if="!prop.confirmed && authStore.canManage"
                      size="small"
                      type="primary"
                      :loading="prop.confirming"
                      @click="approve(prop)"
                    >
                      Approve
                    </n-button>
                    <span v-else-if="prop.confirmed" class="approved-tag">
                      <Check :size="13" /> Applied
                    </span>
                  </div>
                </div>

                <!-- Assistant Turn Footer (Copy & Elapsed Time) -->
                <div v-if="!msg.streaming && msg.content" class="asst-footer">
                  <button
                    type="button"
                    class="footer-act-btn"
                    :class="{ copied: copiedIdx === i }"
                    @click="copyReply(msg.content, i)"
                  >
                    <Check v-if="copiedIdx === i" :size="12" />
                    <Copy v-else :size="12" />
                    <span>{{ copiedIdx === i ? 'Copied' : 'Copy' }}</span>
                  </button>
                  <span v-if="msg.elapsedSec" class="elapsed-label pi-mono">{{ msg.elapsedSec }}s</span>
                </div>
              </article>
            </template>
          </div>

          <!-- Follow-up Suggestion Chips -->
          <div v-if="messages.length > 0 && !loading" class="quick-strip">
            <button
              v-for="s in prompts.slice(0, 2)"
              :key="s"
              type="button"
              class="mini-prompt-chip"
              @click="askPrompt(s)"
            >
              {{ s }}
            </button>
          </div>

          <!-- Multi-Line Auto-Growing Composer -->
          <form class="composer-shell" @submit.prevent="send">
            <div class="composer-box">
              <textarea
                ref="inputEl"
                v-model="draft"
                rows="1"
                class="composer-textarea"
                placeholder="Ask Yukti why sales moved, stock risks, or pricing…"
                :disabled="loading"
                @input="autoResizeInput"
                @keydown="handleComposerKeydown"
              ></textarea>

              <button
                v-if="loading"
                type="button"
                class="composer-stop-btn"
                title="Stop generating"
                aria-label="Stop generating"
                @click="stopGeneration"
              >
                <Square :size="12" fill="currentColor" />
              </button>
              <button
                v-else
                type="submit"
                class="composer-send-btn"
                :disabled="!draft.trim()"
                title="Send (Enter)"
                aria-label="Send message"
              >
                <ArrowUp :size="16" />
              </button>
            </div>
            <div class="composer-hint">
              <span><kbd>Enter</kbd> send · <kbd>Shift+Enter</kbd> new line</span>
              <span class="pi-mono">⌘J toggle</span>
            </div>
          </form>
        </aside>
      </Transition>

      <!-- Signature Bottom-Right Floating Assistant Launcher (FAB) -->
      <button
        v-if="!(sizeMode === 'dock' && uiStore.advisorOpen)"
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
import {
  ArrowUp,
  ArrowUpRight,
  Check,
  ChevronDown,
  Copy,
  Maximize2,
  Minimize2,
  PanelRight,
  RotateCcw,
  Sparkles,
  Square,
  X,
} from 'lucide-vue-next'
import { NButton } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { useUiStore } from '@/stores/ui'
import YuktiChart from '@/components/YuktiChart.vue'
import api from '@/services/api'
import { renderMarkdownHtml } from '@/utils/renderMarkdown'

const route = useRoute()
const authStore = useAuthStore()
const trainingStore = useTrainingStore()
const uiStore = useUiStore()

const draft = ref('')
const loading = ref(false)
const sizeMode = ref('compact') // 'compact' | 'wide' | 'dock'
const copiedIdx = ref(-1)
const messages = ref([])
const msgBox = ref(null)
const inputEl = ref(null)
let activeAbortController = null

const PUBLIC_ROUTES = new Set(['home', 'login', 'register', 'forgot-password', 'reset-password'])
const showAssistant = computed(() => authStore.isAuthenticated && !PUBLIC_ROUTES.has(String(route.name || '')))

const ROUTE_LABELS = {
  dashboard: 'Overview',
  'decision-lab': 'Decision Lab',
  predictions: 'Price Simulator',
  products: 'Catalog',
  orders: 'Sales & Orders',
  inventory: 'Inventory',
  'ab-tests': 'Experiments',
  reports: 'Reports',
  team: 'Team',
  admin: 'Admin',
}

const pageContextLabel = computed(() => ROUTE_LABELS[String(route.name || '')] || 'Workspace')

const sizeTooltip = computed(() => {
  if (sizeMode.value === 'compact') return 'Expand wider for tables & charts'
  if (sizeMode.value === 'wide') return 'Dock full-height to right side'
  return 'Return to floating window'
})

function cycleSizeMode() {
  if (sizeMode.value === 'compact') sizeMode.value = 'wide'
  else if (sizeMode.value === 'wide') sizeMode.value = 'dock'
  else sizeMode.value = 'compact'
}

const latestJobId = computed(() => {
  const completed = trainingStore.jobs?.find((j) => j.status === 'completed')
  return completed?.unique_id || null
})

const prompts = computed(() =>
  authStore.isEmployee
    ? [
        'Which items are running low on stock?',
        'Compare our top selling products in a table',
        'Were there any unusual sales spikes or drops?',
        'Which repeat customers are overdue to reorder?',
      ]
    : [
        'Why did revenue change in our latest period?',
        'Show our top products by revenue and margin in a table',
        'Which items risk stocking out before supplier delivery?',
        'Which repeat buyers are overdue to reorder?',
      ]
)

function formatAssistantHtml(msg) {
  return renderMarkdownHtml(msg.content, msg.streaming)
}

function formatActionKind(actionType) {
  const map = {
    apply_price: 'PRICE UPDATE',
    create_ab_test: 'PRICE EXPERIMENT',
    add_calendar_event: 'CALENDAR EVENT',
  }
  return map[actionType] || 'RECOMMENDED ACTION'
}

function scrollToBottom(force = false) {
  const el = msgBox.value
  if (!el) return
  const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 140
  if (force || nearBottom) {
    el.scrollTop = el.scrollHeight
  }
}

function autoResizeInput() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 118)}px`
}

function handleComposerKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

async function copyReply(text, idx) {
  try {
    await navigator.clipboard.writeText(text)
    copiedIdx.value = idx
    setTimeout(() => {
      if (copiedIdx.value === idx) copiedIdx.value = -1
    }, 1800)
  } catch {
    toast.error('Could not copy text')
  }
}

function stopGeneration() {
  if (activeAbortController) {
    activeAbortController.abort()
    activeAbortController = null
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
      autoResizeInput()
      inputEl.value?.focus()
      scrollToBottom(true)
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
    autoResizeInput()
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
    grid: { top: 16, right: 12, bottom: 22, left: 10, containLabel: true },
    xAxis: { type: 'category', data: spec.labels || [] },
    yAxis: { type: 'value' },
    series: (spec.datasets || []).map((ds, idx) => ({
      name: ds.label || `Series ${idx + 1}`,
      type: isBar ? 'bar' : 'line',
      smooth: 0.32,
      barMaxWidth: 24,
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
  await nextTick()
  if (inputEl.value) inputEl.value.style.height = 'auto'

  loading.value = true
  const startedAt = performance.now()

  const assistantMsg = {
    role: 'assistant',
    content: '',
    statusStep: 'Connecting to Yukti intelligence…',
    steps: [],
    showTrace: false,
    streaming: true,
    elapsedSec: null,
    proposals: [],
    charts: [],
  }
  messages.value.push(assistantMsg)
  const msgRef = messages.value[messages.value.length - 1]
  await nextTick()
  scrollToBottom(true)

  const baseUrl = (api.defaults.baseURL || '').replace(/\/$/, '')
  const streamUrl = `${baseUrl}/intelligence/chat/stream`
  const payload = {
    message: q,
    history: historySnapshot,
    training_job_id: latestJobId.value,
  }

  activeAbortController = new AbortController()

  try {
    const resp = await fetch(streamUrl, {
      method: 'POST',
      credentials: 'include',
      signal: activeAbortController.signal,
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
          if (!msgRef.steps.includes(parsed.step)) {
            msgRef.steps.push(parsed.step)
          }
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
  } catch (err) {
    if (err?.name === 'AbortError') {
      if (!msgRef.content) msgRef.content = '*Response paused.*'
    } else {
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
    }
  } finally {
    activeAbortController = null
    msgRef.streaming = false
    msgRef.statusStep = ''
    msgRef.elapsedSec = ((performance.now() - startedAt) / 1000).toFixed(1)
    loading.value = false
    await nextTick()
    scrollToBottom()
    inputEl.value?.focus()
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

.yukti-assistant-root.docked {
  right: 12px;
  top: 12px;
  bottom: 12px;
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
  transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.2s ease;
  overflow: hidden;
}

.assistant-fab:hover {
  transform: translateY(-2px) scale(1.02);
  box-shadow:
    0 16px 34px -6px rgba(16, 185, 129, 0.65),
    0 0 0 1px rgba(255, 255, 255, 0.2) inset;
}

.assistant-fab.open {
  width: 48px;
  height: 48px;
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

/* Window Modes: Compact / Wide / Full-Height Dock */
.assistant-window {
  margin-bottom: 12px;
  width: min(445px, calc(100vw - 32px));
  height: min(630px, calc(100vh - 104px));
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  border-radius: 20px;
  box-shadow:
    0 28px 68px -12px rgba(0, 0, 0, 0.56),
    0 0 0 1px rgba(16, 185, 129, 0.14);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: width 0.24s cubic-bezier(0.16, 1, 0.3, 1), height 0.24s cubic-bezier(0.16, 1, 0.3, 1);
}

.assistant-window.mode-wide {
  width: min(640px, calc(100vw - 32px));
  height: min(740px, calc(100vh - 96px));
}

.assistant-window.mode-dock {
  margin-bottom: 0;
  width: min(520px, calc(100vw - 24px));
  height: 100%;
  border-radius: 18px;
}

/* Window Header */
.win-head {
  padding: 13px 16px;
  border-bottom: 1px solid var(--hairline);
  background:
    radial-gradient(ellipse 290px 95px at 10% 0%, var(--brand-soft), transparent 76%),
    var(--surface);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-shrink: 0;
}

.win-brand {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}

.orb-avatar {
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.2), rgba(5, 150, 105, 0.08));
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
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #10b981;
  border: 2px solid var(--surface);
}

.win-brand-text {
  min-width: 0;
}

.win-title-row {
  display: flex;
  align-items: center;
  gap: 7px;
}

.win-title-row strong {
  font-size: 13.8px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--ink);
}

.ctx-badge {
  font-size: 9.5px;
  font-weight: 650;
  padding: 1.5px 7px;
  border-radius: 999px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline-strong);
  color: var(--ink-2);
}

.win-sub {
  display: block;
  font-size: 11px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 1px;
}

.win-controls {
  display: flex;
  align-items: center;
  gap: 3px;
}

.win-icon-btn {
  width: 29px;
  height: 29px;
  border: 0;
  background: transparent;
  color: var(--ink-3);
  border-radius: 8px;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.14s, color 0.14s;
}

.win-icon-btn:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

/* Thread Feed */
.win-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  scroll-behavior: smooth;
}

.win-welcome {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.welcome-hero {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 15px;
  border-radius: 14px;
  background:
    radial-gradient(ellipse 220px 100px at 0% 0%, var(--brand-soft), transparent 75%),
    var(--bg-subtle);
  border: 1px solid var(--hairline);
}

.welcome-orb {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.welcome-hero strong {
  display: block;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
  margin-bottom: 3px;
}

.welcome-hero p {
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.5;
}

.welcome-kicker {
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--ink-3);
  margin-top: 4px;
}

.prompt-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.prompt-card {
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  color: var(--ink-2);
  padding: 11px 13px;
  border-radius: 11px;
  font-size: 12.5px;
  font-weight: 500;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  text-align: left;
  cursor: pointer;
  transition: all 0.15s ease;
}

.prompt-card:hover {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  color: var(--ink);
  transform: translateX(2px);
}

.prompt-arrow {
  flex-shrink: 0;
  color: var(--brand);
}

/* User Message Card */
.turn-user {
  display: flex;
  justify-content: flex-end;
}

.user-card {
  max-width: 84%;
  padding: 10px 14px;
  border-radius: 15px 15px 4px 15px;
  background: linear-gradient(135deg, #059669 0%, #0d9488 100%);
  color: #ffffff;
  font-size: 13px;
  line-height: 1.52;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 4px 14px -4px rgba(5, 150, 105, 0.38);
}

/* Assistant Editorial Turn */
.turn-assistant {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 13px 15px;
  border-radius: 14px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
}

.asst-meta-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.asst-identity {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: var(--ink-2);
}

.asst-mini-orb {
  width: 20px;
  height: 20px;
  border-radius: 6px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
}

.live-step-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  font-weight: 600;
  color: var(--brand);
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
}

.step-spinner {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1.8px solid var(--brand-border);
  border-top-color: var(--brand);
  animation: spin 0.75s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.trace-toggle-btn {
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink-3);
  font-size: 11px;
  font-weight: 550;
  padding: 2px 8px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  transition: border-color 0.14s, color 0.14s;
}

.trace-toggle-btn:hover {
  border-color: var(--brand-border);
  color: var(--ink);
}

.trace-check {
  color: var(--brand);
}

.trace-chev {
  transition: transform 0.16s ease;
}

.trace-chev.open {
  transform: rotate(180deg);
}

.trace-drawer {
  padding: 8px 10px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.trace-step-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--ink-3);
}

.trace-row-ico {
  color: var(--brand);
  flex-shrink: 0;
}

/* Skeleton Loader Before First Streamed Token */
.thinking-skeleton {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 4px 0 2px;
}

.sk-line {
  height: 11px;
  border-radius: 6px;
  background: linear-gradient(90deg, var(--hairline) 25%, var(--hairline-strong) 50%, var(--hairline) 75%);
  background-size: 200% 100%;
  animation: shimmer 1.3s infinite linear;
}

.sk-line.w-85 { width: 85%; }
.sk-line.w-60 { width: 58%; }

@keyframes shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

/* ============================================================
   EXECUTIVE MARKDOWN PROSE TYPOGRAPHY (.yukti-prose)
   ============================================================ */
.yukti-prose {
  font-size: 13px;
  line-height: 1.62;
  color: var(--ink);
  word-break: break-word;
}

.yukti-prose.is-streaming > :deep(*:last-child)::after {
  content: '▍';
  display: inline-block;
  margin-left: 3px;
  color: var(--brand);
  font-weight: 700;
  animation: blinkCursor 0.85s steps(2, start) infinite;
}

@keyframes blinkCursor {
  to { visibility: hidden; }
}

.yukti-prose :deep(p) {
  margin: 0 0 10px;
}

.yukti-prose :deep(p:last-child) {
  margin-bottom: 0;
}

.yukti-prose :deep(strong) {
  font-weight: 700;
  color: var(--ink);
}

.yukti-prose :deep(h1),
.yukti-prose :deep(h2),
.yukti-prose :deep(h3),
.yukti-prose :deep(h4) {
  font-weight: 750;
  letter-spacing: -0.02em;
  color: var(--ink);
  margin: 14px 0 7px;
  line-height: 1.3;
}

.yukti-prose :deep(h1:first-child),
.yukti-prose :deep(h2:first-child),
.yukti-prose :deep(h3:first-child),
.yukti-prose :deep(h4:first-child) {
  margin-top: 2px;
}

.yukti-prose :deep(h1),
.yukti-prose :deep(h2) {
  font-size: 14.5px;
  padding-bottom: 5px;
  border-bottom: 1px solid var(--hairline);
}

.yukti-prose :deep(h3),
.yukti-prose :deep(h4) {
  font-size: 13.5px;
}

.yukti-prose :deep(ul),
.yukti-prose :deep(ol) {
  margin: 6px 0 11px;
  padding-left: 19px;
}

.yukti-prose :deep(ul) {
  list-style-type: disc;
}

.yukti-prose :deep(ol) {
  list-style-type: decimal;
}

.yukti-prose :deep(li) {
  margin-bottom: 5px;
  padding-left: 2px;
}

.yukti-prose :deep(li::marker) {
  color: var(--brand);
  font-weight: 700;
}

.yukti-prose :deep(li > p) {
  margin-bottom: 4px;
}

/* Executive Takeaway Blockquote */
.yukti-prose :deep(blockquote) {
  margin: 8px 0 12px;
  padding: 9px 12px;
  border-left: 3px solid var(--brand);
  border-radius: 0 9px 9px 0;
  background: var(--brand-soft);
  color: var(--ink);
  font-size: 12.6px;
}

.yukti-prose :deep(blockquote p:last-child) {
  margin-bottom: 0;
}

/* Inline SKU & Metric Code Pills */
.yukti-prose :deep(:not(pre) > code) {
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 600;
  padding: 1.5px 6px;
  border-radius: 5px;
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  color: var(--brand);
}

/* Fenced Code Blocks */
.yukti-prose :deep(pre) {
  margin: 9px 0 12px;
  padding: 11px 13px;
  border-radius: 10px;
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 11.8px;
  line-height: 1.5;
}

.yukti-prose :deep(pre code) {
  background: transparent;
  border: 0;
  padding: 0;
  color: var(--ink);
}

/* Executive Data Tables */
.yukti-prose :deep(.prose-table-wrap) {
  margin: 10px 0 12px;
  width: 100%;
  overflow-x: auto;
  border-radius: 10px;
  border: 1px solid var(--hairline-strong);
  background: var(--surface);
}

.yukti-prose :deep(table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.yukti-prose :deep(thead) {
  background: var(--bg-subtle);
  border-bottom: 1px solid var(--hairline-strong);
}

.yukti-prose :deep(th) {
  padding: 8px 11px;
  text-align: left;
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-3);
  white-space: nowrap;
}

.yukti-prose :deep(td) {
  padding: 8px 11px;
  border-top: 1px solid var(--hairline);
  color: var(--ink);
  vertical-align: top;
}

.yukti-prose :deep(tbody tr:hover) {
  background: var(--bg-hover);
}

.yukti-prose :deep(hr) {
  border: 0;
  border-top: 1px solid var(--hairline);
  margin: 12px 0;
}

.yukti-prose :deep(a) {
  color: var(--brand);
  text-decoration: underline;
  text-underline-offset: 2px;
}

/* Inline Charts & Action Proposal Cards */
.msg-charts {
  margin-top: 4px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.msg-chart-card {
  padding: 11px 12px;
  border-radius: 11px;
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
}

.msg-chart-head {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 6px;
}

.chart-tag {
  font-size: 9px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--brand-soft);
  color: var(--brand);
}

.msg-chart-title {
  font-size: 12px;
  font-weight: 650;
  color: var(--ink);
  margin: 0;
}

.msg-proposals {
  margin-top: 4px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.prop-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--surface);
  border: 1px solid var(--brand-border);
  box-shadow: 0 2px 10px -4px rgba(16, 185, 129, 0.25);
}

.prop-info {
  min-width: 0;
}

.prop-kind {
  display: inline-block;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--brand);
  margin-bottom: 2px;
}

.prop-summary {
  margin: 0;
  font-size: 12.2px;
  font-weight: 600;
  color: var(--ink);
}

.approved-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--brand);
  font-size: 11.5px;
  font-weight: 700;
  white-space: nowrap;
}

/* Assistant Turn Footer */
.asst-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 6px;
  border-top: 1px solid var(--hairline);
}

.footer-act-btn {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: 11px;
  font-weight: 550;
  padding: 3px 7px;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  transition: background 0.14s, color 0.14s;
}

.footer-act-btn:hover {
  background: var(--surface);
  color: var(--ink);
}

.footer-act-btn.copied {
  color: var(--brand);
}

.elapsed-label {
  font-size: 10.5px;
  color: var(--ink-4);
}

/* Follow-up Quick Strip */
.quick-strip {
  padding: 7px 14px;
  border-top: 1px solid var(--hairline);
  display: flex;
  gap: 6px;
  overflow-x: auto;
  flex-shrink: 0;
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

/* Multi-Line Auto-Growing Composer */
.composer-shell {
  padding: 10px 14px 9px;
  border-top: 1px solid var(--hairline);
  background: var(--surface);
  flex-shrink: 0;
}

.composer-box {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 7px 8px 7px 12px;
  border-radius: 13px;
  border: 1px solid var(--hairline-strong);
  background: var(--bg-subtle);
  transition: border-color 0.15s, box-shadow 0.15s;
}

.composer-box:focus-within {
  border-color: var(--brand);
  box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.14);
}

.composer-textarea {
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-family: inherit;
  font-size: 13px;
  line-height: 1.45;
  resize: none;
  max-height: 118px;
  padding: 4px 0;
  outline: none;
}

.composer-textarea::placeholder {
  color: var(--ink-3);
}

.composer-send-btn,
.composer-stop-btn {
  width: 32px;
  height: 32px;
  border-radius: 9px;
  border: 0;
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: transform 0.14s, opacity 0.14s;
}

.composer-send-btn {
  background: var(--brand-solid);
  color: #ffffff;
}

.composer-send-btn:hover:not(:disabled) {
  transform: translateY(-1px);
}

.composer-send-btn:disabled {
  opacity: 0.38;
  cursor: not-allowed;
}

.composer-stop-btn {
  background: rgba(244, 63, 94, 0.14);
  border: 1px solid rgba(244, 63, 94, 0.35);
  color: var(--danger);
}

.composer-hint {
  margin-top: 5px;
  padding: 0 4px;
  display: flex;
  justify-content: space-between;
  font-size: 10px;
  color: var(--ink-4);
}

.composer-hint kbd {
  font-family: var(--font-mono);
  font-size: 9.5px;
  padding: 0 4px;
  border-radius: 3px;
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
}

.assistant-pop-enter-active,
.assistant-pop-leave-active {
  transition: opacity 0.18s ease, transform 0.22s cubic-bezier(0.16, 1, 0.3, 1);
  transform-origin: bottom right;
}

.assistant-pop-enter-from,
.assistant-pop-leave-to {
  opacity: 0;
  transform: translateY(14px) scale(0.96);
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
