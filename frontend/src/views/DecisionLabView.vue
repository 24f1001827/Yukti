<template>
  <AppShell
    section="Decision Lab"
    title="Decision Lab &amp; Retention Watch"
    subtitle="Stress-test price, cost, and promotional scenarios before changing your business, and spot repeat customers overdue to reorder."
  >
    <template #actions>
      <n-button secondary @click="askYuktiScenario">
        <template #icon><Sparkles :size="14" /></template>
        Ask Yukti to Evaluate
      </n-button>
      <n-button secondary @click="resetSliders">
        <template #icon><RotateCcw :size="14" /></template>
        Reset Baseline
      </n-button>
    </template>

    <!-- SCENARIO PRESETS BAR -->
    <div class="preset-strip">
      <span class="preset-kicker pi-mono">QUICK SCENARIOS:</span>
      <button
        v-for="pr in visiblePresets"
        :key="pr.id"
        class="preset-pill"
        :class="{ active: activePresetId === pr.id }"
        @click="applyPreset(pr)"
      >
        {{ pr.label }}
      </button>
    </div>

    <!-- MULTI-VARIABLE WHAT-IF SCENARIO SIMULATOR -->
    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.26 }"
    >
      <section class="lab-card pi-surface-pad">
        <div class="lab-head">
          <div>
            <div class="lab-eyebrow">MULTI-VARIABLE WHAT-IF SANDBOX</div>
            <h2 class="pi-section-title">Portfolio Scenario Simulator</h2>
            <p class="pi-section-sub">
              Combine price adjustments, supplier cost shifts, and promotional traffic surges to forecast {{ horizonDays }}-day financial and stock impact.
            </p>
          </div>

          <div class="lab-filters">
            <n-select
              v-if="categoryOptions.length > 1"
              v-model:value="selectedCategory"
              size="small"
              :options="categoryOptions"
              style="width: 185px"
              @update:value="runSimulation"
            />
            <div class="seg-group">
              <button
                v-for="hOpt in [14, 30, 60]"
                :key="hOpt"
                class="seg-btn"
                :class="{ active: horizonDays === hOpt }"
                @click="setHorizon(hOpt)"
              >
                {{ hOpt }}d
              </button>
            </div>
          </div>
        </div>

        <!-- Sliders Grid -->
        <div class="sliders-grid" :class="{ 'two-cols': authStore.isEmployee }">
          <!-- Price Change Slider -->
          <div class="slider-box">
            <div class="slider-top">
              <span>Catalog Price Shift</span>
              <strong class="pi-mono" :class="toneClass(priceChangePct)">
                {{ priceChangePct > 0 ? `+${priceChangePct}%` : `${priceChangePct}%` }}
              </strong>
            </div>
            <input
              v-model.number="priceChangePct"
              type="range"
              min="-30"
              max="30"
              step="1"
              class="yukti-slider"
              @input="scheduleSimulation"
            />
            <div class="slider-scale pi-mono">
              <span>-30% discount</span>
              <span>0%</span>
              <span>+30% hike</span>
            </div>
          </div>

          <!-- Supplier Unit Cost Slider (Owner / Admin Only) -->
          <div v-if="!authStore.isEmployee" class="slider-box">
            <div class="slider-top">
              <span>Supplier Unit Cost Shift</span>
              <strong class="pi-mono" :class="toneClass(-costChangePct)">
                {{ costChangePct > 0 ? `+${costChangePct}%` : `${costChangePct}%` }}
              </strong>
            </div>
            <input
              v-model.number="costChangePct"
              type="range"
              min="-20"
              max="40"
              step="1"
              class="yukti-slider"
              @input="scheduleSimulation"
            />
            <div class="slider-scale pi-mono">
              <span>-20% savings</span>
              <span>0%</span>
              <span>+40% cost shock</span>
            </div>
          </div>

          <!-- Promo / Marketing Demand Lift Slider -->
          <div class="slider-box">
            <div class="slider-top">
              <span>Promo / Traffic Surge</span>
              <strong class="pi-mono" :class="toneClass(promoLiftPct)">
                {{ promoLiftPct > 0 ? `+${promoLiftPct}%` : `${promoLiftPct}%` }}
              </strong>
            </div>
            <input
              v-model.number="promoLiftPct"
              type="range"
              min="-30"
              max="50"
              step="1"
              class="yukti-slider"
              @input="scheduleSimulation"
            />
            <div class="slider-scale pi-mono">
              <span>-30% slump</span>
              <span>0%</span>
              <span>+50% campaign lift</span>
            </div>
          </div>
        </div>

        <!-- Simulated Outcome KPIs -->
        <div v-if="simResult" class="outcome-grid" :class="{ 'three-cols': authStore.isEmployee }">
          <div class="outcome-box highlight">
            <span class="out-label">Projected {{ simResult.horizon_days }}d Revenue</span>
            <strong class="out-val pi-mono">₹{{ fmtMoney(simResult.scenario.revenue) }}</strong>
            <span class="out-delta pi-mono" :class="deltaClass(simResult.deltas.revenue_delta)">
              {{ fmtSignedMoney(simResult.deltas.revenue_delta) }} ({{ fmtSignedPct(simResult.deltas.revenue_pct) }}) vs ₹{{ fmtMoney(simResult.baseline.revenue) }}
            </span>
          </div>

          <div v-if="!authStore.isEmployee && simResult.scenario.profit != null" class="outcome-box">
            <span class="out-label">Projected {{ simResult.horizon_days }}d Net Profit</span>
            <strong class="out-val pi-mono">₹{{ fmtMoney(simResult.scenario.profit) }}</strong>
            <span class="out-delta pi-mono" :class="deltaClass(simResult.deltas.profit_delta)">
              {{ fmtSignedMoney(simResult.deltas.profit_delta) }} ({{ simResult.scenario.margin_pct }}% margin, {{ fmtSignedPts(simResult.deltas.margin_pts_delta) }})
            </span>
          </div>

          <div class="outcome-box">
            <span class="out-label">Projected Unit Volume</span>
            <strong class="out-val pi-tabular">{{ Math.round(simResult.scenario.units).toLocaleString('en-IN') }} units</strong>
            <span class="out-delta pi-mono" :class="deltaClass(simResult.deltas.units_delta)">
              {{ simResult.deltas.units_delta >= 0 ? '+' : '' }}{{ Math.round(simResult.deltas.units_delta) }} units ({{ fmtSignedPct(simResult.deltas.units_pct) }})
            </span>
          </div>

          <div class="outcome-box" :class="{ danger: simResult.stockout_collisions?.length > 0 }">
            <span class="out-label">Stockout Collisions</span>
            <strong class="out-val pi-tabular">
              {{ simResult.stockout_collisions?.length || 0 }} SKU(s)
            </strong>
            <span class="out-delta">
              {{
                simResult.stockout_collisions?.length
                  ? 'Will run out before supplier delivery'
                  : 'Current stock covers scenario'
              }}
            </span>
          </div>
        </div>

        <!-- ECharts Baseline vs Scenario Comparison + Stockout Collisions -->
        <div v-if="simResult && simResult.skus_evaluated > 0" class="lab-split">
          <div class="chart-panel">
            <p class="sub-panel-title">Baseline vs. Simulated Revenue by Top Products ({{ simResult.horizon_days }} Days)</p>
            <YuktiChart :option="scenarioChartOption" height="260px" />
          </div>

          <div class="collision-panel">
            <div class="collision-head">
              <p class="sub-panel-title">
                <AlertTriangle v-if="simResult.stockout_collisions?.length" :size="14" class="warn-ico" />
                Stock Runway Collision Check
              </p>
              <n-button size="tiny" secondary @click="router.push('/inventory')">Open Inventory</n-button>
            </div>

            <div v-if="!simResult.stockout_collisions?.length" class="collision-empty">
              <strong>No stockout collisions detected</strong>
              <p>All analyzed products have enough stock on hand to survive supplier lead times under this scenario.</p>
            </div>

            <div v-else class="collision-list">
              <div v-for="col in simResult.stockout_collisions.slice(0, 5)" :key="col.product_id" class="collision-item">
                <div class="col-main">
                  <strong>{{ col.product_name }} <span class="pi-sku-pill">{{ col.product_id }}</span></strong>
                  <span>
                    Runs out in <b>{{ col.days_until_stockout }}d</b> vs <b>{{ col.lead_time_days }}d</b> supplier lead time ({{ col.stock_on_hand }} in stock)
                  </span>
                </div>
                <div class="col-right">
                  <span class="risk-pill pi-mono">Order +{{ col.recommended_order_qty }} u</span>
                  <small class="pi-mono">₹{{ fmtMoney(col.revenue_at_risk) }} at risk</small>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- SKU Breakdown Table -->
        <div v-if="simResult?.sku_breakdown?.length" style="margin-top: 18px">
          <p class="sub-panel-title" style="margin-bottom: 8px">Per-Product Scenario Breakdown</p>
          <n-data-table
            :columns="skuColumns"
            :data="simResult.sku_breakdown"
            :pagination="{ pageSize: 8 }"
            :bordered="false"
            :striped="true"
            size="small"
          />
        </div>
      </section>
    </Motion>

    <!-- CUSTOMER RETENTION & REPEAT-CYCLE WATCH -->
    <Motion
      :initial="{ opacity: 0, y: 12 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28, delay: 0.08 }"
    >
      <section class="pi-surface" style="margin-top: 22px">
        <div class="ret-header">
          <div>
            <div class="lab-eyebrow">CUSTOMER INTELLIGENCE</div>
            <h2 class="pi-section-title">Repeat Buyer &amp; Churn Watch</h2>
            <p class="pi-section-sub">
              Tracks each repeat buyer's average reorder interval and flags accounts overdue past 1.8× their normal purchase cycle.
            </p>
          </div>

          <div class="ret-kpis" v-if="retention">
            <div class="ret-pill">
              <span>Repeat Rate</span>
              <strong class="pi-mono">{{ retention.repeat_rate_pct }}%</strong>
            </div>
            <div class="ret-pill">
              <span>Repeat Buyers</span>
              <strong class="pi-tabular">{{ retention.repeat_customers_count }} / {{ retention.total_identified_customers }}</strong>
            </div>
            <div class="ret-pill" :class="{ warn: retention.at_risk_count > 0 }">
              <span>Overdue Accounts</span>
              <strong class="pi-tabular">{{ retention.at_risk_count }}</strong>
            </div>
          </div>
        </div>

        <div class="tabs-bar">
          <button
            class="tab-btn"
            :class="{ active: retentionTab === 'at_risk' }"
            @click="retentionTab = 'at_risk'"
          >
            Overdue Repeat Buyers ({{ retention?.at_risk_count || 0 }})
          </button>
          <button
            class="tab-btn"
            :class="{ active: retentionTab === 'top' }"
            @click="retentionTab = 'top'"
          >
            Top Customers by Spend ({{ retention?.top_customers?.length || 0 }})
          </button>
        </div>

        <div v-if="retentionTab === 'at_risk' && !retention?.at_risk_customers?.length" class="ret-empty">
          No overdue repeat buyers right now — repeat customers are ordering within their expected cycle.
        </div>
        <n-data-table
          v-else
          :columns="customerColumns"
          :data="retentionTab === 'at_risk' ? (retention?.at_risk_customers || []) : (retention?.top_customers || [])"
          :bordered="false"
          :striped="true"
          size="small"
        />
      </section>
    </Motion>
  </AppShell>
</template>

<script setup>
import { computed, h, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { AlertTriangle, RotateCcw, Sparkles } from 'lucide-vue-next'
import { NButton, NDataTable, NSelect, NTag } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import AppShell from '@/components/AppShell.vue'
import YuktiChart from '@/components/YuktiChart.vue'
import api from '@/services/api'

const router = useRouter()
const authStore = useAuthStore()
const uiStore = useUiStore()

const priceChangePct = ref(0)
const costChangePct = ref(0)
const promoLiftPct = ref(0)
const horizonDays = ref(30)
const selectedCategory = ref('all')
const activePresetId = ref('baseline')

const simResult = ref(null)
const retention = ref(null)
const retentionTab = ref('at_risk')
let debounceTimer = null

const presets = [
  { id: 'baseline', label: 'Current Baseline', price: 0, cost: 0, promo: 0, ownerOnly: false },
  { id: 'margin-up', label: 'Margin Lift (+8% Price)', price: 8, cost: 0, promo: 0, ownerOnly: false },
  { id: 'festival', label: 'Festival Sale (-12% Price, +28% Traffic)', price: -12, cost: 0, promo: 28, ownerOnly: false },
  { id: 'cost-shock', label: 'Supplier Hike Defense (+10% Cost, +7% Price)', price: 7, cost: 10, promo: 0, ownerOnly: true },
  { id: 'demand-dip', label: 'Off-Season Slump (-20% Demand)', price: 0, cost: 0, promo: -20, ownerOnly: false },
]

const visiblePresets = computed(() =>
  presets.filter((p) => !p.ownerOnly || !authStore.isEmployee)
)

const categoryOptions = computed(() => {
  const opts = [{ label: 'All Categories', value: 'all' }]
  for (const c of simResult.value?.categories || []) {
    opts.push({ label: c, value: c })
  }
  return opts
})

function fmtMoney(v) {
  return Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })
}

function fmtSignedMoney(v) {
  const n = Number(v || 0)
  return `${n >= 0 ? '+' : '-'}₹${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function fmtSignedPct(v) {
  const n = Number(v || 0)
  return `${n >= 0 ? '+' : ''}${n.toFixed(1)}%`
}

function fmtSignedPts(v) {
  const n = Number(v || 0)
  return `${n >= 0 ? '+' : ''}${n.toFixed(1)} pts`
}

function toneClass(val) {
  if (val > 0) return 'pos-txt'
  if (val < 0) return 'warn-txt'
  return ''
}

function deltaClass(val) {
  if (val > 0) return 'pos-txt'
  if (val < 0) return 'neg-txt'
  return 'muted-txt'
}

function applyPreset(pr) {
  activePresetId.value = pr.id
  priceChangePct.value = pr.price
  costChangePct.value = authStore.isEmployee ? 0 : pr.cost
  promoLiftPct.value = pr.promo
  runSimulation()
}

function resetSliders() {
  applyPreset(presets[0])
}

function setHorizon(days) {
  horizonDays.value = days
  runSimulation()
}

function scheduleSimulation() {
  activePresetId.value = ''
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    runSimulation()
  }, 180)
}

async function runSimulation() {
  try {
    const res = await api.post('/intelligence/simulate-scenario', {
      price_change_pct: priceChangePct.value,
      cost_change_pct: authStore.isEmployee ? 0 : costChangePct.value,
      promo_demand_lift_pct: promoLiftPct.value,
      horizon_days: horizonDays.value,
      category: selectedCategory.value,
    })
    simResult.value = res.data
  } catch {
    // Keep prior result on transient network hiccup
  }
}

async function loadRetention() {
  try {
    const res = await api.get('/intelligence/customers')
    retention.value = res.data
    if (!res.data?.at_risk_customers?.length && res.data?.top_customers?.length) {
      retentionTab.value = 'top'
    }
  } catch {
    retention.value = null
  }
}

function askYuktiScenario() {
  const costPart = authStore.isEmployee ? '' : `, supplier costs shift ${costChangePct.value}%`
  uiStore.openAdvisor(
    `Evaluate this ${horizonDays.value}-day business scenario: catalog prices shift ${priceChangePct.value}%${costPart}, and promo traffic shifts ${promoLiftPct.value}%. Which products benefit most and how do we prevent stockouts?`
  )
}

const scenarioChartOption = computed(() => {
  const rows = (simResult.value?.sku_breakdown || []).slice(0, 7)
  return {
    legend: { show: true },
    xAxis: {
      type: 'category',
      data: rows.map((r) => r.product_id),
    },
    yAxis: {
      type: 'value',
      axisLabel: { formatter: (v) => `₹${Number(v).toLocaleString('en-IN')}` },
    },
    series: [
      {
        name: 'Baseline Revenue',
        type: 'bar',
        barMaxWidth: 22,
        data: rows.map((r) => r.baseline_revenue),
        itemStyle: { color: '#64748b', borderRadius: [4, 4, 0, 0] },
      },
      {
        name: 'Simulated Revenue',
        type: 'bar',
        barMaxWidth: 22,
        data: rows.map((r) => r.scenario_revenue),
        itemStyle: { color: '#10b981', borderRadius: [4, 4, 0, 0] },
      },
    ],
  }
})

const skuColumns = computed(() => {
  const cols = [
    {
      title: 'Product',
      key: 'product_name',
      render: (r) => h('div', { style: 'display:flex;align-items:center;gap:7px' }, [
        h('span', { class: 'pi-sku-pill' }, r.product_id),
        h('strong', { style: 'font-size:12.5px' }, r.product_name),
      ]),
    },
    {
      title: 'Price Move',
      key: 'price',
      render: (r) => h('div', { style: 'display:flex;align-items:center;gap:6px' }, [
        h('span', { class: 'pi-mono' }, `₹${r.baseline_price} → ₹${r.simulated_price}`),
        r.limit_warning ? h(NTag, { type: 'warning', size: 'tiny' }, { default: () => r.limit_warning }) : null,
      ]),
    },
    {
      title: 'Units',
      key: 'units',
      render: (r) => h('span', { class: 'pi-tabular' }, `${r.baseline_units} → ${r.scenario_units}`),
    },
    {
      title: 'Revenue Impact',
      key: 'revenue_delta',
      render: (r) => h(
        'strong',
        { class: 'pi-mono', style: `color:${r.revenue_delta >= 0 ? 'var(--brand)' : 'var(--danger)'}` },
        `${r.revenue_delta >= 0 ? '+' : '-'}₹${Math.abs(r.revenue_delta).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
      ),
    },
  ]

  if (!authStore.isEmployee) {
    cols.push({
      title: 'Profit Impact',
      key: 'profit_delta',
      render: (r) => h(
        'span',
        { class: 'pi-mono', style: `color:${(r.profit_delta || 0) >= 0 ? 'var(--brand)' : 'var(--danger)'}` },
        r.profit_delta != null ? `${r.profit_delta >= 0 ? '+' : '-'}₹${Math.abs(r.profit_delta).toLocaleString('en-IN', { maximumFractionDigits: 0 })}` : '—'
      ),
    })
  }

  cols.push({
    title: 'Stock Runway',
    key: 'days_until_stockout',
    render: (r) =>
      r.days_until_stockout != null
        ? h(
            NTag,
            { type: r.days_until_stockout <= 10 ? 'error' : r.days_until_stockout <= 21 ? 'warning' : 'success', size: 'tiny', round: true },
            { default: () => `${r.days_until_stockout}d cover` }
          )
        : '—',
  })

  return cols
})

const customerColumns = computed(() => [
  {
    title: 'Customer',
    key: 'customer_name',
    render: (r) => h('div', { style: 'display:flex;flex-direction:column' }, [
      h('strong', { style: 'font-size:12.5px;color:var(--ink)' }, r.customer_name),
      (r.customer_phone || r.customer_email)
        ? h(
            'span',
            { class: 'pi-mono', style: 'font-size:11px;color:var(--ink-3)' },
            [r.customer_phone, r.customer_email].filter(Boolean).join(' · ')
          )
        : null,
    ]),
  },
  { title: 'Orders', key: 'orders_count', render: (r) => h('span', { class: 'pi-tabular' }, r.orders_count) },
  {
    title: 'Total Spend',
    key: 'total_spent',
    render: (r) => h('strong', { class: 'pi-mono' }, `₹${Number(r.total_spent).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`),
  },
  {
    title: 'Usual Cycle',
    key: 'avg_cycle_days',
    render: (r) => h('span', { class: 'pi-mono' }, r.avg_cycle_days != null ? `Every ${r.avg_cycle_days}d` : 'Single order'),
  },
  {
    title: 'Inactive For',
    key: 'days_since_last_order',
    render: (r) => h('span', { class: 'pi-mono' }, `${r.days_since_last_order}d (last: ${r.last_order})`),
  },
  {
    title: 'Status',
    key: 'status',
    render: (r) => {
      const map = {
        at_risk: { type: 'warning', label: 'Overdue' },
        loyal: { type: 'success', label: 'Active Repeat' },
        new: { type: 'info', label: 'First-Time' },
      }
      const cfg = map[r.status] || map.new
      return h(NTag, { type: cfg.type, size: 'tiny', round: true }, { default: () => cfg.label })
    },
  },
  {
    title: '',
    key: 'ask',
    align: 'right',
    render: (r) =>
      h(
        NButton,
        {
          size: 'tiny',
          quaternary: true,
          onClick: () =>
            uiStore.openAdvisor(
              `Review customer ${r.customer_name} (${r.orders_count} orders, ₹${r.total_spent} spent, last order ${r.last_order}) and suggest a retention offer.`
            ),
        },
        { default: () => 'Ask Yukti' }
      ),
  },
])

onMounted(() => {
  runSimulation()
  loadRetention()
})
</script>

<style scoped>
.preset-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.preset-kicker {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  margin-right: 4px;
}

.preset-pill {
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--hairline-strong);
  background: var(--surface);
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.14s ease;
}

.preset-pill:hover {
  border-color: var(--brand-border);
  color: var(--ink);
}

.preset-pill.active {
  background: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--brand);
}

.lab-card {
  border-color: var(--brand-border);
  background:
    radial-gradient(ellipse 520px 210px at 8% 0%, var(--brand-soft), transparent 72%),
    var(--surface);
}

.lab-eyebrow {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--brand);
  margin-bottom: 3px;
}

.lab-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

.lab-filters {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.seg-group {
  display: inline-flex;
  padding: 3px;
  border-radius: 9px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  gap: 2px;
}

.seg-btn {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: 12px;
  font-weight: 600;
  padding: 5px 11px;
  border-radius: 6px;
  cursor: pointer;
}

.seg-btn.active {
  background: var(--surface-raised);
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}

.sliders-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
  margin-bottom: 18px;
}

.sliders-grid.two-cols {
  grid-template-columns: repeat(2, 1fr);
}

.slider-box {
  padding: 14px 16px;
  border-radius: 11px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.slider-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12.5px;
  font-weight: 650;
  color: var(--ink-2);
}

.slider-top strong {
  font-size: 15px;
  color: var(--ink);
}

.yukti-slider {
  width: 100%;
  height: 6px;
  appearance: none;
  border-radius: 999px;
  background: var(--hairline-strong);
  outline: none;
  cursor: pointer;
}

.yukti-slider::-webkit-slider-thumb {
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--brand);
  border: 3px solid var(--surface);
  box-shadow: 0 0 0 3px var(--brand-ring);
  cursor: grab;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  font-size: 10.5px;
  color: var(--ink-3);
}

.outcome-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 18px;
}

.outcome-grid.three-cols {
  grid-template-columns: repeat(3, 1fr);
}

.outcome-box {
  padding: 13px 15px;
  border-radius: 10px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.outcome-box.highlight {
  background: var(--brand-soft);
  border-color: var(--brand-border);
}

.outcome-box.danger {
  border-color: var(--warn-border);
}

.out-label {
  font-size: 11px;
  font-weight: 650;
  color: var(--ink-3);
}

.out-val {
  font-size: 21px;
  font-weight: 750;
  color: var(--ink);
  letter-spacing: -0.02em;
}

.out-delta {
  font-size: 11px;
  color: var(--ink-3);
}

.pos-txt { color: var(--brand) !important; font-weight: 650; }
.warn-txt { color: var(--warn) !important; font-weight: 650; }
.neg-txt { color: var(--danger) !important; font-weight: 650; }
.muted-txt { color: var(--ink-3); }

.lab-split {
  display: grid;
  grid-template-columns: 1.25fr 1fr;
  gap: 16px;
}

.chart-panel,
.collision-panel {
  padding: 14px 16px;
  border-radius: 11px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
}

.sub-panel-title {
  font-size: 12.5px;
  font-weight: 650;
  color: var(--ink);
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.warn-ico {
  color: var(--warn);
}

.collision-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
}

.collision-empty {
  padding: 26px 14px;
  text-align: center;
  color: var(--ink-3);
  font-size: 12.5px;
}

.collision-empty strong {
  display: block;
  color: var(--brand);
  margin-bottom: 4px;
}

.collision-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.collision-item {
  padding: 9px 11px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.col-main strong {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: var(--ink);
}

.col-main span {
  font-size: 11.5px;
  color: var(--ink-3);
}

.col-right {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  flex-shrink: 0;
}

.risk-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--warn-soft);
  border: 1px solid var(--warn-border);
  color: var(--warn);
}

.col-right small {
  font-size: 10.5px;
  color: var(--ink-3);
}

.ret-header {
  padding: 20px 22px 14px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}

.ret-kpis {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.ret-pill {
  padding: 8px 13px;
  border-radius: 10px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
}

.ret-pill.warn {
  border-color: var(--warn-border);
}

.ret-pill span {
  font-size: 10.5px;
  color: var(--ink-3);
  font-weight: 600;
}

.ret-pill strong {
  font-size: 16px;
  color: var(--ink);
}

.tabs-bar {
  display: flex;
  gap: 4px;
  padding: 8px 16px;
  border-top: 1px solid var(--hairline);
  border-bottom: 1px solid var(--hairline);
}

.tab-btn {
  height: 31px;
  padding: 0 13px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}

.tab-btn.active {
  background: var(--bg-subtle);
  border-color: var(--brand-border);
  color: var(--ink);
}

.ret-empty {
  padding: 28px 20px;
  text-align: center;
  font-size: 13px;
  color: var(--ink-3);
}

@media (max-width: 1020px) {
  .sliders-grid,
  .sliders-grid.two-cols,
  .lab-split {
    grid-template-columns: 1fr;
  }
  .outcome-grid,
  .outcome-grid.three-cols {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
