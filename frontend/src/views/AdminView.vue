<template>
  <AppShell
    section="Platform Control Plane"
    title="Admin Console"
    subtitle="Manage pilot workspaces, monitor cross-tenant forecast runs, test outbound email, and inspect runtime health."
  >
    <template #actions>
      <button
        v-if="overview"
        class="reg-pill"
        :class="overview.system.registration_enabled ? 'open' : 'invite'"
        type="button"
        @click="toggleRegistration"
      >
        <span class="reg-dot"></span>
        {{ overview.system.registration_enabled ? 'Signups: Open' : 'Signups: Invite-Only' }}
      </button>
      <n-button secondary :loading="loading" @click="loadAll">
        <template #icon><RefreshCw :size="14" /></template>
        Refresh
      </n-button>
      <n-button type="primary" @click="openProvisionModal">
        <template #icon><UserPlus :size="15" /></template>
        Provision Workspace
      </n-button>
    </template>

    <KpiStrip :items="kpiItems" />

    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28 }"
    >
      <div class="pi-surface">
        <!-- Control Plane Tabs -->
        <div class="tabs-bar">
          <button
            v-for="t in tabItems"
            :key="t.key"
            class="tab-btn"
            :class="{ active: activeTab === t.key }"
            @click="activeTab = t.key"
          >
            <component :is="t.icon" :size="14" />
            <span>{{ t.label }}</span>
            <span v-if="t.count != null" class="tab-count pi-mono">{{ t.count }}</span>
          </button>
        </div>

        <!-- TAB 1: WORKSPACES & TENANTS -->
        <div v-if="activeTab === 'workspaces'">
          <div class="sub-toolbar">
            <n-input
              v-model:value="wsSearch"
              placeholder="Filter workspaces by owner or email…"
              clearable
              size="small"
              style="width: 280px"
            >
              <template #prefix><Search :size="13" style="color: var(--ink-3)" /></template>
            </n-input>
            <span class="toolbar-note">
              Showing {{ filteredWorkspaces.length }} workspace(s)
            </span>
          </div>

          <n-data-table
            :columns="workspaceColumns"
            :data="filteredWorkspaces"
            :loading="loading"
            :bordered="false"
            :striped="true"
            :pagination="{ pageSize: 12 }"
          />
        </div>

        <!-- TAB 2: GLOBAL FORECAST JOBS -->
        <div v-else-if="activeTab === 'jobs'">
          <div class="sub-toolbar">
            <div>
              <strong style="font-size: 13px; color: var(--ink)">Cross-Workspace Forecast Queue</strong>
              <span style="margin-left: 8px; font-size: 12px; color: var(--ink-3)">
                Latest 60 price-elasticity runs across all tenants
              </span>
            </div>
            <n-button size="small" secondary :loading="recovering" @click="recoverStale">
              Recover Stuck Jobs
            </n-button>
          </div>

          <n-data-table
            :columns="jobColumns"
            :data="jobs"
            :loading="loading"
            :bordered="false"
            :striped="true"
            :pagination="{ pageSize: 15 }"
          />
        </div>

        <!-- TAB 3: EMAIL & SCHEDULER -->
        <div v-else-if="activeTab === 'email'" style="padding: 20px 24px">
          <div class="email-top-grid">
            <div class="diag-card">
              <div class="diag-head">
                <Mail :size="16" style="color: var(--brand)" />
                <strong>Live Outbound Email Test</strong>
              </div>
              <p class="diag-sub">
                <template v-if="overview?.system?.smtp_configured">
                  Transport: <code class="pi-mono">{{ overview.system.smtp_host }}</code> (sender <code class="pi-mono">{{ overview.system.smtp_from }}</code>)
                </template>
                <template v-else>
                  Set <code>BREVO_API_KEY</code> (recommended on Render Free — uses HTTPS port 443), <code>RESEND_API_KEY</code>, or <code>SMTP_HOST</code>.
                </template>
              </p>
              <div class="smtp-row">
                <n-input v-model:value="testEmailTo" placeholder="recipient@company.com" size="small" />
                <n-button
                  type="primary"
                  size="small"
                  :loading="sendingTestEmail"
                  :disabled="!testEmailTo.trim()"
                  @click="sendTestEmail"
                >
                  Send Test Email
                </n-button>
              </div>
            </div>

            <div class="diag-card">
              <div class="diag-head">
                <Clock :size="16" style="color: var(--brand)" />
                <strong>Background Scheduler ({{ overview?.system?.scheduler_timezone || 'UTC' }})</strong>
              </div>
              <p class="diag-sub">
                Status:
                <strong :style="{ color: overview?.system?.scheduler_running ? 'var(--brand)' : 'var(--warn)' }">
                  {{ overview?.system?.scheduler_running ? 'Running' : 'Stopped (set RUN_SCHEDULER=true)' }}
                </strong>
              </p>
              <div v-if="overview?.system?.scheduler_jobs?.length" class="sched-jobs">
                <div v-for="sj in overview.system.scheduler_jobs" :key="sj.id" class="sched-job-pill pi-mono">
                  <span>{{ sj.id }}</span>
                  <span>next: {{ formatDate(sj.next_run_time) }}</span>
                </div>
              </div>
              <p v-else class="diag-sub" style="margin-top: 6px">
                Enable <code>RUN_SCHEDULER=true</code> in production to run 15-min report checks and nightly evaluations.
              </p>
            </div>
          </div>

          <h3 class="sub-heading">Recent Report Deliveries Across Workspaces</h3>
          <n-data-table
            :columns="emailColumns"
            :data="emailRuns"
            :bordered="false"
            :striped="true"
            size="small"
            :pagination="{ pageSize: 12 }"
          />
        </div>

        <!-- TAB 4: SYSTEM HEALTH & ADMIN CONFIG -->
        <div v-else-if="activeTab === 'system'" style="padding: 22px 24px">
          <div class="sys-grid">
            <div class="sys-card">
              <span class="sys-label">Database Engine</span>
              <strong class="sys-val pi-mono">
                {{ overview?.system?.database_dialect || 'unknown' }}
              </strong>
              <span class="sys-badge" :class="overview?.system?.database_ok ? 'ok' : 'warn'">
                {{ overview?.system?.database_ok ? 'Healthy · Connected' : 'Connection Error' }}
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Yukti AI Advisor LLM</span>
              <strong class="sys-val pi-mono">
                {{ overview?.system?.llm_provider || 'groq' }}
              </strong>
              <span class="sys-badge" :class="overview?.system?.llm_key_configured ? 'ok' : 'warn'">
                {{ overview?.system?.llm_key_configured ? 'API Key Configured' : 'Deterministic Fallback Mode' }}
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Training Job Queue</span>
              <strong class="sys-val pi-mono">
                {{ overview?.system?.job_queue_backend || 'auto' }}
              </strong>
              <span class="sys-badge ok">
                {{ overview?.system?.redis_configured ? 'Redis Worker Ready' : 'In-Process Background Worker' }}
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Public Account Signups</span>
              <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 4px">
                <strong class="sys-val">
                  {{ overview?.system?.registration_enabled ? 'Enabled' : 'Invite-Only' }}
                </strong>
                <n-switch
                  :value="Boolean(overview?.system?.registration_enabled)"
                  @update:value="toggleRegistration"
                />
              </div>
              <span class="sys-note">Disable during private concierge pilots so only provisioned owners can sign in.</span>
            </div>
          </div>

          <div class="cli-box">
            <div class="diag-head" style="margin-bottom: 8px">
              <Terminal :size="16" style="color: var(--brand)" />
              <strong>Admin Configuration Reference (.env &amp; CLI)</strong>
            </div>
            <p class="diag-sub" style="margin-bottom: 12px">
              You can configure Platform Administrators automatically via environment variables on startup, or promote/create admins anytime using the backend CLI:
            </p>
            <pre class="code-block pi-mono"># Option 1 — Automatic startup bootstrap / promotion in backend/.env
INITIAL_ADMIN_EMAIL=founder@yourdomain.com
INITIAL_ADMIN_PASSWORD=YourStrong12CharPassword!

# Option 2 — Promote or create admins anytime via CLI (inside backend/)
python manage_admin.py list
python manage_admin.py promote founder@yourdomain.com
python manage_admin.py create ops@yourdomain.com --name "Ops Admin" --password "StrongPassword123!"</pre>
          </div>
        </div>

        <!-- TAB 5: OBSERVABILITY & APM -->
        <div v-else-if="activeTab === 'observability'" style="padding: 22px 24px">
          <div class="sys-grid">
            <div class="sys-card">
              <span class="sys-label">HTTP Latency (p50 · p95 · p99)</span>
              <strong class="sys-val pi-mono">
                {{ obs?.http?.p50_ms ?? 0 }}ms · {{ obs?.http?.p95_ms ?? 0 }}ms · {{ obs?.http?.p99_ms ?? 0 }}ms
              </strong>
              <span class="sys-note">
                Avg {{ obs?.http?.avg_ms ?? 0 }}ms across {{ (obs?.http?.total_requests ?? 0).toLocaleString('en-US') }} requests
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Traffic &amp; Error Rate</span>
              <strong class="sys-val pi-mono">
                {{ obs?.http?.error_5xx_rate_pct ?? 0 }}% <span style="font-size: 12px; font-weight: 500; color: var(--ink-3)">5xx rate</span>
              </strong>
              <span class="sys-badge" :class="(obs?.http?.status_5xx || 0) === 0 ? 'ok' : 'warn'">
                2xx: {{ obs?.http?.status_2xx ?? 0 }} · 4xx: {{ obs?.http?.status_4xx ?? 0 }} · 5xx: {{ obs?.http?.status_5xx ?? 0 }}
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Yukti AI Advisor Telemetry</span>
              <strong class="sys-val pi-mono">
                {{ obs?.ai_advisor?.total_queries ?? 0 }} queries
              </strong>
              <span class="sys-note">
                {{ obs?.ai_advisor?.tool_calls ?? 0 }} tool calls · {{ obs?.ai_advisor?.proposals_confirmed ?? 0 }}/{{ obs?.ai_advisor?.proposals_created ?? 0 }} actions approved · p95 {{ obs?.ai_advisor?.p95_ms ?? 0 }}ms
              </span>
            </div>

            <div class="sys-card">
              <span class="sys-label">Process Uptime &amp; Prometheus</span>
              <strong class="sys-val pi-mono">
                {{ formatUptime(obs?.uptime_seconds) }}
              </strong>
              <div style="display: flex; align-items: center; gap: 8px; margin-top: 2px">
                <n-button size="tiny" secondary :loading="loadingMetrics" @click="openMetricsPreview">
                  Inspect /metrics
                </n-button>
                <span class="sys-note">{{ obs?.http?.in_flight ?? 0 }} in-flight</span>
              </div>
            </div>
          </div>

          <!-- Integrations Strip -->
          <div class="obs-integrations">
            <span class="obs-chip ok">X-Request-ID Correlation: Active</span>
            <span class="obs-chip ok">Prometheus /metrics: Active</span>
            <span class="obs-chip" :class="obs?.integrations?.langsmith_enabled ? 'ok' : ''">
              LangSmith Tracing: {{ obs?.integrations?.langsmith_enabled ? `Active (${obs.integrations.langsmith_project})` : 'Standby (LANGCHAIN_TRACING_V2)' }}
            </span>
            <span class="obs-chip" :class="obs?.integrations?.sentry_active ? 'ok' : ''">
              Sentry Alerting: {{ obs?.integrations?.sentry_active ? 'Active' : 'Standby (SENTRY_DSN)' }}
            </span>
            <span class="obs-chip" :class="obs?.integrations?.mlflow_configured ? 'ok' : ''">
              MLflow Registry: {{ obs?.integrations?.mlflow_configured ? 'Connected' : 'Local Bundles' }}
            </span>
            <span class="obs-chip">
              Log Format: {{ (obs?.integrations?.log_format || 'text').toUpperCase() }}
            </span>
          </div>

          <!-- Top Routes Latency Breakdown -->
          <h3 class="sub-heading" style="margin-top: 20px">Endpoint Latency &amp; Status Breakdown</h3>
          <n-data-table
            :columns="routeColumns"
            :data="obs?.top_routes || []"
            :bordered="false"
            :striped="true"
            size="small"
            :pagination="{ pageSize: 10 }"
          />

          <!-- Recent Error Feed -->
          <h3 class="sub-heading" style="margin-top: 22px">Recent 4xx / 5xx Request Events</h3>
          <div v-if="!obs?.recent_errors?.length" class="diag-card" style="color: var(--ink-3); font-size: 12.5px">
            Zero abnormal HTTP errors recorded since server startup.
          </div>
          <n-data-table
            v-else
            :columns="errorColumns"
            :data="obs.recent_errors"
            :bordered="false"
            :striped="true"
            size="small"
            :pagination="{ pageSize: 8 }"
          />
        </div>
      </div>
    </Motion>

    <!-- Provision Pilot Workspace Modal -->
    <n-modal v-model:show="showProvisionModal" preset="card" title="Provision New Workspace" style="width: 480px">
      <div class="modal-form">
        <label>Workspace / Owner Name <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="provForm.name" placeholder="e.g. Aarav Roasters Pvt Ltd" />

        <label>Owner Email <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="provForm.email" placeholder="owner@company.com" />

        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px">
          <div>
            <label>Initial Password (min. 8 chars) <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="provForm.password" type="password" show-password-on="click" placeholder="••••••••" />
          </div>
          <div>
            <label>Account Role <span class="pi-req" aria-hidden="true">*</span></label>
            <n-select
              v-model:value="provForm.role"
              :options="[
                { label: 'Workspace Owner', value: 'owner' },
                { label: 'Platform Admin', value: 'admin' },
              ]"
            />
          </div>
        </div>

        <div class="seed-box">
          <n-checkbox v-model:checked="provForm.seed_demo">
            <strong>Seed realistic demo catalog &amp; 36 days of orders</strong>
          </n-checkbox>
          <p class="seed-sub">
            Pre-loads 4 specialty SKUs with unit costs, min/max limits, and ~70 historical orders so the workspace is ready for live pitch demos immediately.
          </p>
        </div>

        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 10px">
          <n-button @click="showProvisionModal = false">Cancel</n-button>
          <n-button type="primary" :loading="provisioning" @click="submitProvision">
            Create Workspace
          </n-button>
        </div>
      </div>
    </n-modal>

    <!-- Reset User Password Modal -->
    <n-modal v-model:show="showPwModal" preset="card" :title="`Reset Password · ${pwTarget?.name || ''}`" style="width: 420px">
      <div class="modal-form">
        <p style="margin: 0; font-size: 12.5px; color: var(--ink-3)">
          Set a new password for <strong style="color: var(--ink)">{{ pwTarget?.email }}</strong>.
        </p>
        <label>New Password (min. 8 characters) <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="newPasswordVal" type="password" show-password-on="click" placeholder="••••••••" />
        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 12px">
          <n-button @click="showPwModal = false">Cancel</n-button>
          <n-button type="primary" :loading="savingPw" @click="submitPwReset">Update Password</n-button>
        </div>
      </div>
    </n-modal>

    <!-- Raw Prometheus /metrics Modal -->
    <n-modal v-model:show="showMetricsModal" preset="card" title="Prometheus Exposition (/metrics)" style="width: 680px">
      <p style="margin: 0 0 10px; font-size: 12.5px; color: var(--ink-3)">
        Point Prometheus, Grafana Alloy, or Datadog at <code class="pi-mono">GET /metrics</code> with <code class="pi-mono">Authorization: Bearer $METRICS_TOKEN</code>.
      </p>
      <pre class="code-block pi-mono" style="max-height: 380px; overflow-y: auto">{{ rawMetricsText }}</pre>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { computed, h, onMounted, ref } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import {
  Activity,
  Building2,
  Clock,
  Cpu,
  Gauge,
  Mail,
  RefreshCw,
  Search,
  Terminal,
  UserPlus,
} from 'lucide-vue-next'
import {
  NButton,
  NCheckbox,
  NDataTable,
  NInput,
  NModal,
  NPopconfirm,
  NSelect,
  NSwitch,
  NTag,
} from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'
import api from '@/services/api'

const authStore = useAuthStore()

const loading = ref(false)
const activeTab = ref('workspaces')
const overview = ref(null)
const obs = ref(null)
const workspaces = ref([])
const jobs = ref([])
const emailRuns = ref([])
const wsSearch = ref('')
const showMetricsModal = ref(false)
const rawMetricsText = ref('')
const loadingMetrics = ref(false)

// Provision Modal
const showProvisionModal = ref(false)
const provisioning = ref(false)
const provForm = ref({
  name: '',
  email: '',
  password: '',
  role: 'owner',
  seed_demo: true,
})

// Password Reset Modal
const showPwModal = ref(false)
const pwTarget = ref(null)
const newPasswordVal = ref('')
const savingPw = ref(false)

// Actions
const recovering = ref(false)
const testEmailTo = ref(authStore.user?.email || '')
const sendingTestEmail = ref(false)

const tabItems = computed(() => [
  { key: 'workspaces', label: 'Workspaces', icon: Building2, count: workspaces.value.length },
  { key: 'jobs', label: 'Forecast Engine', icon: Cpu, count: jobs.value.length },
  { key: 'observability', label: 'Observability', icon: Gauge, count: obs.value?.http?.status_5xx || null },
  { key: 'email', label: 'Email & Scheduler', icon: Mail, count: emailRuns.value.length },
  { key: 'system', label: 'System & Setup', icon: Activity, count: null },
])

const kpiItems = computed(() => {
  const k = overview.value?.kpis
  const sys = overview.value?.system
  if (!k) return []
  return [
    {
      label: 'Active Workspaces',
      value: `${k.active_workspaces} / ${k.total_workspaces}`,
      badge: `${k.total_staff} staff`,
      tone: 'pos',
      sub: 'Provisioned owner & admin tenants',
    },
    {
      label: 'Platform Volume',
      value: `$${Number(k.platform_gmv || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`,
      sub: `${k.total_orders.toLocaleString('en-US')} orders · ${k.total_skus} SKUs`,
    },
    {
      label: 'Forecast Runs (24h)',
      value: `${k.jobs_completed_24h} completed`,
      badge: k.jobs_failed_24h > 0 ? `${k.jobs_failed_24h} failed` : k.jobs_running > 0 ? `${k.jobs_running} running` : 'Healthy',
      tone: k.jobs_failed_24h > 0 ? 'warn' : 'pos',
      sub: 'Cross-workspace demand jobs',
    },
    {
      label: 'Infrastructure',
      value: sys?.database_ok ? 'Operational' : 'Degraded',
      badge: sys?.smtp_configured ? 'SMTP Live' : 'Console Mode',
      tone: sys?.database_ok ? 'pos' : 'danger',
      sub: `${k.emails_sent} report emails delivered`,
    },
  ]
})

const filteredWorkspaces = computed(() => {
  const q = wsSearch.value.trim().toLowerCase()
  if (!q) return workspaces.value
  return workspaces.value.filter(
    (w) => w.name?.toLowerCase().includes(q) || w.email?.toLowerCase().includes(q)
  )
})

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const workspaceColumns = computed(() => [
  {
    title: 'Workspace / Owner',
    key: 'name',
    render: (r) =>
      h('div', { style: 'display:flex;flex-direction:column;gap:2px' }, [
        h('strong', { style: 'font-weight:600;color:var(--ink)' }, r.name),
        h('span', { class: 'pi-mono', style: 'font-size:11.5px;color:var(--ink-3)' }, r.email),
      ]),
  },
  {
    title: 'Role & Status',
    key: 'role',
    render: (r) =>
      h('div', { style: 'display:flex;gap:6px;align-items:center;flex-wrap:wrap' }, [
        h(
          NTag,
          { type: r.role === 'admin' ? 'info' : 'default', size: 'small', round: true },
          { default: () => (r.role === 'admin' ? 'Admin' : 'Owner') }
        ),
        h(
          NTag,
          { type: r.is_active ? 'success' : 'error', size: 'small', round: true },
          { default: () => (r.is_active ? 'Active' : 'Suspended') }
        ),
      ]),
  },
  {
    title: 'Catalog & Staff',
    key: 'usage',
    render: (r) =>
      h('span', { class: 'pi-tabular', style: 'font-size:12.5px' }, `${r.sku_count} SKUs · ${r.staff_count} staff`),
  },
  {
    title: 'Orders & GMV',
    key: 'orders',
    render: (r) =>
      h('div', { style: 'display:flex;flex-direction:column;gap:1px' }, [
        h('strong', { class: 'pi-mono' }, `$${Number(r.gross_revenue || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}`),
        h('span', { style: 'font-size:11px;color:var(--ink-3)' }, `${r.order_count} orders`),
      ]),
  },
  {
    title: 'Latest Forecast',
    key: 'forecast',
    render: (r) => {
      if (!r.last_forecast_status) return h('span', { style: 'color:var(--ink-4);font-size:12px' }, 'None yet')
      const t = { completed: 'success', failed: 'error', training: 'warning', pending: 'default' }[r.last_forecast_status] || 'default'
      return h('div', { style: 'display:flex;flex-direction:column;gap:2px' }, [
        h(NTag, { type: t, size: 'tiny', round: true, style: 'width:fit-content' }, { default: () => r.last_forecast_status }),
        h('span', { style: 'font-size:11px;color:var(--ink-3)' }, formatDate(r.last_forecast_at)),
      ])
    },
  },
  {
    title: '',
    key: 'actions',
    align: 'right',
    render: (r) => {
      const isSelf = r.id === authStore.user?.id
      return h('div', { style: 'display:flex;justify-content:flex-end;gap:6px;flex-wrap:wrap' }, [
        h(
          NButton,
          { size: 'tiny', secondary: true, onClick: () => openPwModal(r) },
          { default: () => 'Password' }
        ),
        !isSelf
          ? h(
              NButton,
              {
                size: 'tiny',
                secondary: true,
                onClick: () => toggleRole(r),
              },
              { default: () => (r.role === 'admin' ? 'Make Owner' : 'Make Admin') }
            )
          : null,
        !isSelf
          ? h(
              NButton,
              {
                size: 'tiny',
                type: r.is_active ? 'warning' : 'primary',
                secondary: true,
                onClick: () => toggleSuspend(r),
              },
              { default: () => (r.is_active ? 'Suspend' : 'Reactivate') }
            )
          : null,
        !isSelf
          ? h(
              NPopconfirm,
              { onPositiveClick: () => deleteWorkspace(r) },
              {
                default: () => `Permanently delete ${r.name} and all its catalog/orders?`,
                trigger: () =>
                  h(NButton, { size: 'tiny', type: 'error', quaternary: true }, { default: () => 'Delete' }),
              }
            )
          : null,
      ])
    },
  },
])

const jobColumns = [
  {
    title: 'Workspace',
    key: 'workspace_name',
    render: (r) =>
      h('div', { style: 'display:flex;flex-direction:column;gap:2px' }, [
        h('strong', { style: 'color:var(--ink)' }, r.workspace_name),
        h('span', { class: 'pi-mono', style: 'font-size:11px;color:var(--ink-3)' }, r.workspace_email),
      ]),
  },
  {
    title: 'Status',
    key: 'status',
    render: (r) => {
      const t = { completed: 'success', failed: 'error', training: 'warning', pending: 'default' }[r.status] || 'default'
      return h(NTag, { type: t, size: 'small', round: true }, { default: () => r.status })
    },
  },
  { title: 'Trigger', key: 'trigger' },
  {
    title: 'Order Rows',
    key: 'records',
    render: (r) => h('span', { class: 'pi-mono' }, r.records ?? '—'),
  },
  {
    title: 'Fit Score',
    key: 'fit_score',
    render: (r) =>
      r.fit_score != null
        ? h('strong', { class: 'pi-mono', style: 'color:var(--brand)' }, `${r.fit_score}%`)
        : '—',
  },
  {
    title: 'Duration',
    key: 'duration_sec',
    render: (r) => h('span', { class: 'pi-mono' }, r.duration_sec != null ? `${r.duration_sec}s` : '—'),
  },
  {
    title: 'Started',
    key: 'created_at',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:11.5px' }, formatDate(r.created_at)),
  },
  {
    title: 'Details',
    key: 'error_message',
    render: (r) =>
      r.error_message
        ? h('span', { style: 'color:var(--danger);font-size:12px' }, r.error_message)
        : h('span', { style: 'color:var(--ink-4)' }, 'OK'),
  },
]

const emailColumns = [
  {
    title: 'Time',
    key: 'created_at',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:11.5px' }, formatDate(r.created_at)),
  },
  { title: 'Workspace', key: 'workspace_name' },
  {
    title: 'Period',
    key: 'period',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:11.5px' }, `${r.period_start} → ${r.period_end}`),
  },
  { title: 'Trigger', key: 'trigger' },
  {
    title: 'Recipients',
    key: 'recipients',
    render: (r) => (r.recipients || []).join(', '),
  },
  {
    title: 'Status',
    key: 'status',
    render: (r) =>
      h('div', { style: 'display:flex;align-items:center;gap:6px' }, [
        h(NTag, { type: r.status === 'sent' ? 'success' : 'error', size: 'tiny', round: true }, { default: () => r.status }),
        r.error ? h('span', { style: 'font-size:11px;color:var(--danger)' }, r.error) : null,
      ]),
  },
]

const routeColumns = [
  {
    title: 'Method',
    key: 'method',
    width: 90,
    render: (r) => h('span', { class: 'pi-sku-pill' }, r.method),
  },
  {
    title: 'Route Template',
    key: 'route',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:12px;color:var(--ink)' }, r.route),
  },
  {
    title: 'Calls',
    key: 'calls',
    render: (r) => h('strong', { class: 'pi-mono' }, r.calls),
  },
  {
    title: 'Avg Latency',
    key: 'avg_ms',
    render: (r) => h('span', { class: 'pi-mono' }, `${r.avg_ms}ms`),
  },
  {
    title: 'Max Latency',
    key: 'max_ms',
    render: (r) => h('span', { class: 'pi-mono' }, `${r.max_ms}ms`),
  },
  {
    title: '4xx',
    key: 'errors_4xx',
    render: (r) =>
      h('span', { class: 'pi-mono', style: r.errors_4xx > 0 ? 'color:var(--warn)' : 'color:var(--ink-4)' }, r.errors_4xx),
  },
  {
    title: '5xx',
    key: 'errors_5xx',
    render: (r) =>
      h('strong', { class: 'pi-mono', style: r.errors_5xx > 0 ? 'color:var(--danger)' : 'color:var(--ink-4)' }, r.errors_5xx),
  },
]

const errorColumns = [
  {
    title: 'Timestamp',
    key: 'timestamp',
    width: 155,
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:11.5px' }, formatDate(r.timestamp)),
  },
  {
    title: 'Request ID',
    key: 'request_id',
    width: 140,
    render: (r) => h('span', { class: 'pi-sku-pill' }, r.request_id),
  },
  {
    title: 'Endpoint',
    key: 'path',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:12px' }, `${r.method} ${r.path}`),
  },
  {
    title: 'Status',
    key: 'status_code',
    width: 90,
    render: (r) =>
      h(
        NTag,
        { type: r.status_code >= 500 ? 'error' : 'warning', size: 'tiny', round: true },
        { default: () => String(r.status_code) }
      ),
  },
  {
    title: 'Duration',
    key: 'duration_ms',
    width: 100,
    render: (r) => h('span', { class: 'pi-mono' }, `${r.duration_ms}ms`),
  },
]

function formatUptime(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${s % 60}s`
  return `${s}s`
}

async function openMetricsPreview() {
  loadingMetrics.value = true
  try {
    const res = await api.get('/metrics', { responseType: 'text' })
    rawMetricsText.value = typeof res.data === 'string' ? res.data : JSON.stringify(res.data, null, 2)
    showMetricsModal.value = true
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not fetch /metrics')
  } finally {
    loadingMetrics.value = false
  }
}

async function loadAll() {
  loading.value = true
  try {
    const [ovRes, wsRes, jobsRes, emRes, obsRes] = await Promise.all([
      api.get('/admin/overview'),
      api.get('/admin/workspaces'),
      api.get('/admin/jobs'),
      api.get('/admin/email-runs'),
      api.get('/admin/observability'),
    ])
    overview.value = ovRes.data
    workspaces.value = wsRes.data?.workspaces || []
    jobs.value = jobsRes.data?.jobs || []
    emailRuns.value = emRes.data?.runs || []
    obs.value = obsRes.data
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to load Admin Console data')
  } finally {
    loading.value = false
  }
}

async function toggleRegistration() {
  if (!overview.value) return
  const next = !overview.value.system.registration_enabled
  try {
    const res = await api.put('/admin/settings', { registration_enabled: next })
    overview.value.system.registration_enabled = res.data.registration_enabled
    toast.success(next ? 'Public signups enabled' : 'Switched to Invite-Only mode')
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not update signup mode')
  }
}

function openProvisionModal() {
  provForm.value = { name: '', email: '', password: '', role: 'owner', seed_demo: true }
  showProvisionModal.value = true
}

async function submitProvision() {
  if (!provForm.value.name.trim() || !provForm.value.email.trim() || provForm.value.password.length < 8) {
    toast.error('Enter name, valid email, and a password of at least 8 characters')
    return
  }
  provisioning.value = true
  try {
    const res = await api.post('/admin/workspaces', provForm.value)
    const seededMsg = res.data?.seeded
      ? ` (seeded ${res.data.seeded.products_seeded} SKUs & ${res.data.seeded.orders_seeded} orders)`
      : ''
    toast.success(`Created workspace for ${res.data.email}${seededMsg}`)
    showProvisionModal.value = false
    await loadAll()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to provision workspace')
  } finally {
    provisioning.value = false
  }
}

async function toggleSuspend(ws) {
  try {
    await api.patch(`/admin/users/${ws.id}`, { is_active: !ws.is_active })
    toast.success(`${ws.is_active ? 'Suspended' : 'Reactivated'} ${ws.email}`)
    await loadAll()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not update workspace status')
  }
}

async function toggleRole(ws) {
  const nextRole = ws.role === 'admin' ? 'owner' : 'admin'
  try {
    await api.patch(`/admin/users/${ws.id}`, { role: nextRole })
    toast.success(`Updated ${ws.email} role to ${nextRole}`)
    await loadAll()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not change role')
  }
}

function openPwModal(ws) {
  pwTarget.value = ws
  newPasswordVal.value = ''
  showPwModal.value = true
}

async function submitPwReset() {
  if (!pwTarget.value) return
  if (newPasswordVal.value.length < 8) {
    toast.error('Password must contain at least 8 characters')
    return
  }
  savingPw.value = true
  try {
    await api.put(`/admin/users/${pwTarget.value.id}/password`, { new_password: newPasswordVal.value })
    toast.success(`Updated password for ${pwTarget.value.email}`)
    showPwModal.value = false
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to reset password')
  } finally {
    savingPw.value = false
  }
}

async function deleteWorkspace(ws) {
  try {
    await api.delete(`/admin/workspaces/${ws.id}`)
    toast.success(`Deleted workspace ${ws.email}`)
    await loadAll()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to delete workspace')
  }
}

async function recoverStale() {
  recovering.value = true
  try {
    const res = await api.post('/admin/jobs/recover-stale')
    toast.success(`Checked queue — recovered ${res.data.recovered} stale job(s)`)
    await loadAll()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not recover stale jobs')
  } finally {
    recovering.value = false
  }
}

async function sendTestEmail() {
  sendingTestEmail.value = true
  try {
    const res = await api.post('/admin/test-email', { to_email: testEmailTo.value.trim() })
    toast.success(`Test email delivered to ${res.data.to_email}`)
  } catch (err) {
    toast.error(err.response?.data?.detail || 'SMTP test failed')
  } finally {
    sendingTestEmail.value = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.reg-pill {
  height: 32px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--hairline-strong);
  background: var(--bg-subtle);
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
  transition: border-color 0.14s;
}

.reg-pill.open {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  color: var(--brand);
}

.reg-pill.invite {
  border-color: var(--warn-border);
  background: var(--warn-soft);
  color: var(--warn);
}

.reg-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.tabs-bar {
  display: flex;
  gap: 4px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--hairline);
  overflow-x: auto;
}

.tab-btn {
  height: 34px;
  padding: 0 13px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 550;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.14s ease;
}

.tab-btn:hover {
  background: var(--bg-subtle);
  color: var(--ink);
}

.tab-btn.active {
  background: var(--bg-subtle);
  border-color: var(--brand-border);
  color: var(--ink);
  font-weight: 650;
}

.tab-count {
  font-size: 10.5px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--surface-raised);
  color: var(--ink-3);
}

.sub-toolbar {
  padding: 12px 16px;
  border-bottom: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.toolbar-note {
  font-size: 12px;
  color: var(--ink-3);
}

.email-top-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
  margin-bottom: 22px;
}

.diag-card {
  padding: 16px 18px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
}

.diag-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  color: var(--ink);
  margin-bottom: 6px;
}

.diag-sub {
  font-size: 12.5px;
  color: var(--ink-3);
  line-height: 1.55;
}

.diag-sub code {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface);
  color: var(--brand);
  font-size: 11.5px;
}

.smtp-row {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.sched-jobs {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
}

.sched-job-pill {
  display: flex;
  justify-content: space-between;
  padding: 6px 10px;
  border-radius: 7px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  font-size: 11.5px;
  color: var(--ink-2);
}

.sub-heading {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 10px;
}

.sys-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
  margin-bottom: 20px;
}

.sys-card {
  padding: 16px 18px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sys-label {
  font-size: 11px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-3);
}

.sys-val {
  font-size: 18px;
  font-weight: 700;
  color: var(--ink);
}

.sys-badge {
  width: fit-content;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}

.sys-badge.ok {
  background: var(--pos-soft);
  border: 1px solid var(--brand-border);
  color: var(--pos);
}

.sys-badge.warn {
  background: var(--warn-soft);
  border: 1px solid var(--warn-border);
  color: var(--warn);
}

.sys-note {
  font-size: 11.5px;
  color: var(--ink-3);
  line-height: 1.45;
}

.cli-box {
  padding: 18px 20px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
}

.code-block {
  margin: 0;
  padding: 14px 16px;
  border-radius: 9px;
  background: var(--bg-canvas);
  border: 1px solid var(--hairline);
  color: var(--ink-2);
  font-size: 12px;
  line-height: 1.65;
  overflow-x: auto;
}

.modal-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.modal-form label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-2);
}

.seed-box {
  margin-top: 4px;
  padding: 12px 14px;
  border-radius: 9px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
}

.seed-sub {
  margin: 4px 0 0 24px;
  font-size: 11.5px;
  color: var(--ink-2);
  line-height: 1.45;
}

.obs-integrations {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.obs-chip {
  font-size: 11.5px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-3);
}

.obs-chip.ok {
  background: var(--pos-soft);
  border-color: var(--brand-border);
  color: var(--pos);
}
</style>
