<template>
  <AppShell
    section="Reports"
    title="Executive Reports"
    subtitle="Preview period performance, export clean PDF summaries, and automate scheduled email briefings."
  >
    <template #actions>
      <n-button secondary @click="loadAll">
        <template #icon><RefreshCw :size="14" /></template>
        Refresh
      </n-button>
      <n-button secondary :loading="downloadingPdf" @click="downloadPdf">
        <template #icon><FileDown :size="14" /></template>
        Export PDF
      </n-button>
      <n-button v-if="authStore.canManage" secondary @click="openSendNowModal">
        <template #icon><Mail :size="14" /></template>
        Email Now
      </n-button>
      <n-button v-if="authStore.canManage" type="primary" @click="openCreateModal">
        <template #icon><Plus :size="15" /></template>
        New Schedule
      </n-button>
    </template>

    <!-- Date Range Filter Strip -->
    <div class="period-bar pi-surface">
      <div class="period-left">
        <div class="period-ico"><CalendarRange :size="16" /></div>
        <div>
          <strong class="period-title">Report Period</strong>
          <span class="period-sub">Inspect summary figures and daily revenue curve before exporting</span>
        </div>
      </div>
      <div class="period-inputs">
        <n-input v-model:value="previewStart" placeholder="YYYY-MM-DD" size="small" style="width: 136px" />
        <span style="color: var(--ink-3); font-size: 12px">→</span>
        <n-input v-model:value="previewEnd" placeholder="YYYY-MM-DD" size="small" style="width: 136px" />
        <n-button size="small" type="primary" :loading="reportsStore.previewLoading" @click="loadPreview">
          Update Preview
        </n-button>
      </div>
    </div>

    <n-spin :show="reportsStore.previewLoading">
      <template v-if="preview">
        <div v-if="preview.stale_data_banner" class="pi-banner warn">
          <span>{{ preview.stale_data_banner }}</span>
        </div>

        <div v-if="!preview.has_data" class="pi-surface-pad" style="margin-bottom: 20px; text-align: center; color: var(--ink-3)">
          No order history found yet. Import sales data to populate executive reports.
        </div>

        <template v-else>
          <KpiStrip v-if="previewKpis.length" :items="previewKpis" />

          <!-- Interactive Daily Trend Preview Chart -->
          <Motion
            v-if="preview.trend_rows?.length"
            :initial="{ opacity: 0, y: 10 }"
            :animate="{ opacity: 1, y: 0 }"
            :transition="{ duration: 0.28 }"
          >
            <section class="pi-surface-pad" style="margin-bottom: 20px">
              <div class="pi-section-head">
                <div>
                  <h2 class="pi-section-title">Period Daily Revenue Trend</h2>
                  <p class="pi-section-sub">Included automatically in PDF and scheduled email briefings</p>
                </div>
              </div>
              <YuktiChart :option="reportTrendOption" height="230px" />
            </section>
          </Motion>

          <div v-if="preview.insights?.length" class="insights-callout pi-surface-pad" style="margin-bottom: 20px">
            <h2 class="pi-section-title" style="margin-bottom: 8px">Executive Takeaways</h2>
            <ul class="highlights-list">
              <li v-for="(ins, idx) in preview.insights" :key="idx">{{ ins.replace(/₹/g, '$') }}</li>
            </ul>
          </div>

          <div v-if="preview.top_products?.length || preview.inventory_alerts?.length" class="report-two-col" style="margin-bottom: 20px">
            <section v-if="preview.top_products?.length" class="pi-surface">
              <div class="sub-card-head">
                <h2 class="pi-section-title">Top Performing Products</h2>
              </div>
              <table class="clean-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th style="text-align: right">Revenue</th>
                    <th style="text-align: right">Units</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="p in preview.top_products" :key="p.product_id">
                    <td><strong>{{ p.product_name || p.product_id }}</strong></td>
                    <td style="text-align: right" class="pi-mono">${{ formatNum(p.revenue) }}</td>
                    <td style="text-align: right" class="pi-tabular">{{ formatNum(p.units) }}</td>
                  </tr>
                </tbody>
              </table>
            </section>

            <section v-if="preview.inventory_alerts?.length" class="pi-surface-pad">
              <h2 class="pi-section-title" style="margin-bottom: 12px">
                Items Needing Attention ({{ preview.inventory_alerts.length }})
              </h2>
              <div class="attn-list">
                <div
                  v-for="a in preview.inventory_alerts.slice(0, 5)"
                  :key="a.id"
                  class="attn-row"
                  :class="a.severity"
                >
                  <strong>{{ a.title }}</strong>
                  <span>{{ a.message }}</span>
                </div>
              </div>
            </section>
          </div>
        </template>
      </template>
    </n-spin>

    <!-- Automated Schedules -->
    <section v-if="authStore.canManage" class="pi-surface-pad" style="margin-bottom: 20px">
      <div class="pi-section-head">
        <div>
          <h2 class="pi-section-title">Automated Email Schedules</h2>
          <p class="pi-section-sub">Delivered automatically in your selected timezone</p>
        </div>
      </div>

      <div v-if="!schedules.length" class="empty-inline">
        No recurring schedules configured yet. Click <strong>New Schedule</strong> to automate email briefings.
      </div>
      <div v-else class="sched-list">
        <div v-for="s in schedules" :key="s.id" class="sched-row">
          <div>
            <div class="sched-title-line">
              <strong>{{ s.name }}</strong>
              <span class="mini-badge">{{ s.frequency }}</span>
              <span class="mini-badge" :class="s.is_active ? 'pos' : ''">{{ s.is_active ? 'Active' : 'Paused' }}</span>
              <span v-if="s.attach_pdf" class="mini-badge">PDF included</span>
            </div>
            <p class="sched-meta">
              Sends at <span class="pi-mono">{{ s.send_time }}</span> ({{ s.timezone }}) · {{ s.recipients.join(', ') }}
              <span v-if="s.last_run_at"> · Last sent {{ formatDate(s.last_run_at) }}</span>
            </p>
          </div>
          <div class="sched-actions">
            <n-button size="tiny" secondary :loading="reportsStore.sending" @click="sendScheduleNow(s)">Send Now</n-button>
            <n-button size="tiny" secondary @click="openEditModal(s)">Edit</n-button>
            <n-button size="tiny" type="error" quaternary @click="handleDelete(s.id)">Delete</n-button>
          </div>
        </div>
      </div>
    </section>

    <!-- Delivery History -->
    <section class="pi-surface">
      <div class="sub-card-head">
        <h2 class="pi-section-title">Delivery History</h2>
        <p class="pi-section-sub">Past scheduled and manual report runs</p>
      </div>
      <div v-if="!runs.length" class="empty-inline" style="padding: 28px">No report runs recorded yet.</div>
      <table v-else class="clean-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Period</th>
            <th>Trigger</th>
            <th>Recipients</th>
            <th>Status</th>
            <th style="text-align: right">Export</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in runs" :key="r.id">
            <td class="pi-mono" style="font-size: 12px">{{ formatDate(r.created_at) }}</td>
            <td class="pi-mono" style="font-size: 12px">{{ r.period_start }} → {{ r.period_end }}</td>
            <td>{{ r.trigger }}</td>
            <td>{{ r.recipients.join(', ') }}</td>
            <td>
              <n-tag :type="r.status === 'sent' ? 'success' : 'error'" size="small" round>
                {{ r.status === 'sent' ? 'Sent' : 'Failed' }}
              </n-tag>
              <span v-if="r.error" class="err-note" :title="r.error">{{ r.error }}</span>
            </td>
            <td style="text-align: right">
              <n-button size="tiny" secondary @click="reportsStore.downloadRunPdf(r.id, r.period_end)">PDF</n-button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- Schedule Modal -->
    <n-modal v-model:show="showScheduleModal" preset="card" :title="editingId ? 'Edit Schedule' : 'New Report Schedule'" style="width: 540px">
      <div class="modal-form">
        <label>Schedule Name <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="form.name" placeholder="e.g. Monday Executive Summary" />

        <div class="two-col">
          <div>
            <label>Frequency <span class="pi-req" aria-hidden="true">*</span></label>
            <n-select v-model:value="form.frequency" :options="frequencyOptions" />
          </div>
          <div>
            <label>Send Time (HH:MM) <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="form.send_time" placeholder="09:00" />
          </div>
        </div>

        <div v-if="form.frequency !== 'daily'" class="two-col">
          <div v-if="form.frequency === 'weekly'">
            <label>Day of Week <span class="pi-req" aria-hidden="true">*</span></label>
            <n-select v-model:value="form.day_of_week" :options="weekdayOptions" />
          </div>
          <div v-if="form.frequency === 'monthly'">
            <label>Day of Month (1–28) <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input-number v-model:value="form.day_of_month" :min="1" :max="28" style="width: 100%" />
          </div>
          <div>
            <label>Timezone <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="form.timezone" placeholder="Asia/Kolkata" />
          </div>
        </div>

        <label>Recipients (comma-separated emails) <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="form.recipientsText" placeholder="owner@company.com, team@company.com" />

        <label>Included Sections</label>
        <n-checkbox-group v-model:value="form.sections">
          <div style="display: flex; flex-wrap: wrap; gap: 10px">
            <n-checkbox v-for="sec in sectionOptions" :key="sec.value" :value="sec.value" :label="sec.label" />
          </div>
        </n-checkbox-group>

        <div style="display: flex; gap: 20px; margin-top: 4px">
          <n-checkbox v-model:checked="form.attach_pdf">Attach PDF report</n-checkbox>
          <n-checkbox v-model:checked="form.is_active">Schedule active</n-checkbox>
        </div>

        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 10px">
          <n-button @click="showScheduleModal = false">Cancel</n-button>
          <n-button type="primary" :loading="saving" @click="saveSchedule">Save Schedule</n-button>
        </div>
      </div>
    </n-modal>

    <!-- Send Now Modal -->
    <n-modal v-model:show="showSendModal" preset="card" title="Email Report Now" style="width: 440px">
      <div class="modal-form">
        <label>Recipients (comma-separated) <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="sendForm.recipientsText" placeholder="you@company.com" />
        <div class="two-col">
          <div>
            <label>Period Start <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="sendForm.period_start" placeholder="YYYY-MM-DD" />
          </div>
          <div>
            <label>Period End <span class="pi-req" aria-hidden="true">*</span></label>
            <n-input v-model:value="sendForm.period_end" placeholder="YYYY-MM-DD" />
          </div>
        </div>
        <n-checkbox v-model:checked="sendForm.attach_pdf">Attach PDF report</n-checkbox>
        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 10px">
          <n-button @click="showSendModal = false">Cancel</n-button>
          <n-button type="primary" :loading="reportsStore.sending" @click="submitSendNow">Send Email</n-button>
        </div>
      </div>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import { CalendarRange, FileDown, Mail, Plus, RefreshCw } from 'lucide-vue-next'
import {
  NButton,
  NCheckbox,
  NCheckboxGroup,
  NInput,
  NInputNumber,
  NModal,
  NSelect,
  NSpin,
  NTag,
} from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useReportsStore } from '@/stores/reports'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'
import YuktiChart from '@/components/YuktiChart.vue'

const authStore = useAuthStore()
const reportsStore = useReportsStore()

const saving = ref(false)
const downloadingPdf = ref(false)
const showScheduleModal = ref(false)
const showSendModal = ref(false)
const editingId = ref(null)

const today = new Date()
const weekAgo = new Date(today.getTime() - 7 * 86400000)
const yesterday = new Date(today.getTime() - 86400000)
const fmtIso = (d) => d.toISOString().slice(0, 10)

const previewStart = ref(fmtIso(weekAgo))
const previewEnd = ref(fmtIso(yesterday))

const schedules = computed(() => reportsStore.schedules)
const runs = computed(() => reportsStore.runs)
const preview = computed(() => reportsStore.preview)

const previewKpis = computed(() => {
  const k = preview.value?.kpis
  if (!k) return []
  const d = preview.value?.kpi_deltas || {}
  const list = [
    {
      label: 'Period Revenue',
      value: `$${formatNum(k.revenue)}`,
      sub: d.revenue_arrow ? `${d.revenue_arrow} vs prior period` : 'Selected period',
      tone: d.revenue_pct >= 0 ? 'pos' : d.revenue_pct < 0 ? 'danger' : 'neutral',
    },
  ]
  if (!authStore.isEmployee && k.profit !== null && k.profit !== undefined) {
    list.push({
      label: 'Period Profit',
      value: `$${formatNum(k.profit)}`,
      sub: d.profit_arrow ? `${d.profit_arrow} vs prior period` : 'Net of unit cost',
      tone: d.profit_pct >= 0 ? 'pos' : d.profit_pct < 0 ? 'danger' : 'neutral',
    })
  }
  list.push(
    {
      label: 'Orders Completed',
      value: formatNum(k.orders),
      sub: d.orders_arrow ? `${d.orders_arrow} vs prior period` : 'Total orders',
    },
    {
      label: 'Units Sold',
      value: formatNum(k.units),
      sub: `${previewStart.value} → ${previewEnd.value}`,
    }
  )
  return list
})

const reportTrendOption = computed(() => {
  const rows = preview.value?.trend_rows || []
  return {
    xAxis: {
      type: 'category',
      boundaryGap: true,
      data: rows.map((r) => r.date || r.period || ''),
    },
    yAxis: {
      type: 'value',
      axisLabel: { formatter: (v) => `$${Number(v).toLocaleString()}` },
    },
    series: [
      {
        name: 'Daily Revenue ($)',
        type: 'bar',
        barMaxWidth: 26,
        data: rows.map((r) => Number(r.revenue || 0)),
        itemStyle: {
          color: '#10b981',
          borderRadius: [5, 5, 0, 0],
        },
      },
    ],
  }
})

const frequencyOptions = [
  { label: 'Daily', value: 'daily' },
  { label: 'Weekly', value: 'weekly' },
  { label: 'Monthly', value: 'monthly' },
]

const weekdayOptions = [
  { label: 'Monday', value: 0 },
  { label: 'Tuesday', value: 1 },
  { label: 'Wednesday', value: 2 },
  { label: 'Thursday', value: 3 },
  { label: 'Friday', value: 4 },
  { label: 'Saturday', value: 5 },
  { label: 'Sunday', value: 6 },
]

const sectionOptions = [
  { label: 'Key Metrics', value: 'kpis' },
  { label: 'Daily Trend', value: 'trend' },
  { label: 'Top / Bottom Products', value: 'top_products' },
  { label: 'Stock Alerts', value: 'inventory' },
  { label: 'Price Experiments', value: 'ab_tests' },
  { label: 'Unusual Spikes', value: 'anomalies' },
]

const form = ref({
  name: 'Weekly Executive Summary',
  frequency: 'weekly',
  day_of_week: 0,
  day_of_month: 1,
  send_time: '09:00',
  timezone: 'Asia/Kolkata',
  recipientsText: '',
  sections: ['kpis', 'trend', 'top_products', 'inventory', 'ab_tests', 'anomalies'],
  attach_pdf: true,
  is_active: true,
})

const sendForm = ref({
  recipientsText: '',
  period_start: previewStart.value,
  period_end: previewEnd.value,
  attach_pdf: true,
})

function formatNum(v) {
  return Number(v || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

async function loadPreview() {
  try {
    await reportsStore.fetchPreview(previewStart.value, previewEnd.value)
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to load report preview')
  }
}

async function loadAll() {
  try {
    const tasks = [reportsStore.fetchRuns(), loadPreview()]
    if (authStore.canManage) tasks.push(reportsStore.fetchSchedules())
    await Promise.all(tasks)
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to load reports')
  }
}

async function downloadPdf() {
  downloadingPdf.value = true
  try {
    await reportsStore.downloadPreviewPdf(previewStart.value, previewEnd.value)
    toast.success('Yukti PDF report downloaded')
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to export PDF')
  } finally {
    downloadingPdf.value = false
  }
}

function openCreateModal() {
  editingId.value = null
  form.value = {
    name: 'Weekly Executive Summary',
    frequency: 'weekly',
    day_of_week: 0,
    day_of_month: 1,
    send_time: '09:00',
    timezone: 'Asia/Kolkata',
    recipientsText: authStore.user?.email || '',
    sections: ['kpis', 'trend', 'top_products', 'inventory', 'ab_tests', 'anomalies'],
    attach_pdf: true,
    is_active: true,
  }
  showScheduleModal.value = true
}

function openEditModal(s) {
  editingId.value = s.id
  form.value = {
    name: s.name,
    frequency: s.frequency,
    day_of_week: s.day_of_week ?? 0,
    day_of_month: s.day_of_month ?? 1,
    send_time: s.send_time || '09:00',
    timezone: s.timezone || 'Asia/Kolkata',
    recipientsText: (s.recipients || []).join(', '),
    sections: s.sections || ['kpis', 'trend', 'top_products', 'inventory', 'ab_tests', 'anomalies'],
    attach_pdf: s.attach_pdf,
    is_active: s.is_active,
  }
  showScheduleModal.value = true
}

async function saveSchedule() {
  saving.value = true
  try {
    const payload = {
      name: form.value.name,
      frequency: form.value.frequency,
      day_of_week: form.value.day_of_week,
      day_of_month: form.value.day_of_month,
      send_time: form.value.send_time,
      timezone: form.value.timezone,
      recipients: form.value.recipientsText.split(',').map((s) => s.trim()).filter(Boolean),
      sections: form.value.sections,
      attach_pdf: form.value.attach_pdf,
      is_active: form.value.is_active,
    }
    if (editingId.value) {
      await reportsStore.updateSchedule(editingId.value, payload)
      toast.success('Report schedule updated')
    } else {
      await reportsStore.createSchedule(payload)
      toast.success('Report schedule created')
    }
    showScheduleModal.value = false
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to save schedule')
  } finally {
    saving.value = false
  }
}

async function handleDelete(id) {
  try {
    await reportsStore.deleteSchedule(id)
    toast.success('Schedule deleted')
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to delete schedule')
  }
}

async function sendScheduleNow(s) {
  try {
    const run = await reportsStore.sendNow({ schedule_id: s.id })
    if (run.status === 'sent') {
      toast.success(`Report emailed to ${run.recipients.join(', ')}`)
    } else {
      toast.error(`Delivery failed: ${run.error || 'Email server not configured'}`)
    }
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to send report')
  }
}

function openSendNowModal() {
  sendForm.value = {
    recipientsText: authStore.user?.email || '',
    period_start: previewStart.value,
    period_end: previewEnd.value,
    attach_pdf: true,
  }
  showSendModal.value = true
}

async function submitSendNow() {
  try {
    const recipients = sendForm.value.recipientsText.split(',').map((s) => s.trim()).filter(Boolean)
    const run = await reportsStore.sendNow({
      recipients,
      period_start: sendForm.value.period_start,
      period_end: sendForm.value.period_end,
      attach_pdf: sendForm.value.attach_pdf,
    })
    showSendModal.value = false
    if (run.status === 'sent') {
      toast.success(`Report emailed to ${run.recipients.join(', ')}`)
    } else {
      toast.error(`Delivery recorded as failed: ${run.error || 'Email server not configured'}`)
    }
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to send report')
  }
}

onMounted(loadAll)
</script>

<style scoped>
.period-bar {
  padding: 14px 20px;
  margin-bottom: 18px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.period-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.period-ico {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.period-title {
  display: block;
  font-size: 13.5px;
  color: var(--ink);
}

.period-sub {
  font-size: 12px;
  color: var(--ink-3);
}

.period-inputs {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.highlights-list {
  margin: 0;
  padding-left: 18px;
  color: var(--ink-2);
  font-size: 13px;
  line-height: 1.65;
}

.report-two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 20px;
}

.sub-card-head {
  padding: 16px 20px 12px;
  border-bottom: 1px solid var(--hairline);
}

.clean-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.clean-table th {
  text-align: left;
  font-size: 11px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-3);
  padding: 10px 20px;
  background: var(--bg-subtle);
  border-bottom: 1px solid var(--hairline);
}

.clean-table td {
  padding: 11px 20px;
  border-bottom: 1px solid var(--hairline);
  color: var(--ink);
}

.clean-table tr:last-child td {
  border-bottom: 0;
}

.attn-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.attn-row {
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12.5px;
}

.attn-row.critical {
  background: var(--danger-soft);
  border-color: var(--danger-border);
}

.attn-row span {
  color: var(--ink-2);
  font-size: 12px;
}

.sched-list {
  display: flex;
  flex-direction: column;
}

.sched-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 12px 0;
  border-bottom: 1px solid var(--hairline);
  flex-wrap: wrap;
}

.sched-row:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.sched-title-line {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.mini-badge {
  font-size: 10.5px;
  font-weight: 600;
  text-transform: capitalize;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-2);
}

.mini-badge.pos {
  background: var(--pos-soft);
  border-color: var(--brand-border);
  color: var(--pos);
}

.sched-meta {
  margin-top: 4px;
  font-size: 12px;
  color: var(--ink-3);
}

.sched-actions {
  display: flex;
  gap: 6px;
}

.empty-inline {
  padding: 16px 0 4px;
  color: var(--ink-3);
  font-size: 13px;
}

.err-note {
  margin-left: 8px;
  font-size: 11.5px;
  color: var(--danger);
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

.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
</style>
