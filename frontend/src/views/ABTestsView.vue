<template>
  <AppShell
    section="Price Experiments"
    title="Price Experiments"
    subtitle="Test Option A vs. Option B prices on live orders and verify revenue lift with clear confidence."
  >
    <template #actions>
      <n-button secondary @click="loadData">
        <template #icon><RefreshCw :size="14" /></template>
        Refresh
      </n-button>
      <n-button v-if="authStore.canManage" type="primary" @click="openCreateModal">
        <template #icon><Plus :size="15" /></template>
        New Experiment
      </n-button>
    </template>

    <KpiStrip :items="kpiItems" />

    <n-spin :show="abStore.loading">
      <div v-if="!tests.length" class="empty-box pi-surface">
        <div class="empty-ico"><FlaskConical :size="22" /></div>
        <h3>No price experiments yet</h3>
        <p>Compare a recommended price against your current baseline price to verify lift before rolling out permanently.</p>
        <n-button v-if="authStore.canManage" type="primary" style="margin-top: 14px" @click="openCreateModal">
          Start First Experiment
        </n-button>
      </div>

      <div v-else class="exp-list">
        <Motion
          v-for="(test, idx) in tests"
          :key="test.id"
          :initial="{ opacity: 0, y: 12 }"
          :animate="{ opacity: 1, y: 0 }"
          :transition="{ duration: 0.28, delay: idx * 0.05 }"
        >
          <article class="exp-card pi-surface">
            <div class="exp-head">
              <div>
                <div class="exp-title-row">
                  <h3>{{ test.name }}</h3>
                  <span class="status-pill" :class="test.status">{{ test.status === 'running' ? 'Live Experiment' : 'Concluded' }}</span>
                  <span v-if="test.is_significant" class="conf-pill pos">
                    ★ Clear Winner · {{ Math.round((1 - test.p_value) * 100) }}% confidence
                  </span>
                  <span v-else class="conf-pill">
                    {{ test.p_value !== null ? `${Math.round((1 - test.p_value) * 100)}% confidence (gathering orders)` : 'Collecting daily orders' }}
                  </span>
                </div>
                <p class="exp-meta">
                  Product: <strong>{{ test.product_name }}</strong> <span class="pi-sku-pill">{{ test.product_id }}</span> ·
                  Goal: <strong>{{ formatGoal(test.target_metric) }}</strong> ·
                  Started <span class="pi-mono">{{ test.start_date }}</span>
                  <span v-if="test.end_date"> · Ended <span class="pi-mono">{{ test.end_date }}</span></span>
                </p>
              </div>

              <div v-if="authStore.canManage" class="exp-actions">
                <n-button v-if="test.status === 'running'" size="small" secondary @click="handleSwitch(test)">
                  Switch Live to Option {{ test.active_variant === 'A' ? 'B' : 'A' }}
                </n-button>
                <n-button v-if="test.status === 'running'" type="primary" size="small" @click="handleComplete(test)">
                  Conclude &amp; Apply Winner
                </n-button>
                <n-button quaternary type="error" size="small" @click="handleDelete(test.id)">
                  Delete
                </n-button>
              </div>
            </div>

            <div class="exp-grid">
              <!-- Option A -->
              <div class="opt-cell" :class="{ live: test.active_variant === 'A' && test.status === 'running', winner: test.winner === 'A' }">
                <div class="opt-top">
                  <span class="opt-label">Option A · Baseline</span>
                  <span v-if="test.active_variant === 'A' && test.status === 'running'" class="live-chip">LIVE</span>
                  <span v-if="test.winner === 'A'" class="win-chip">WINNER</span>
                </div>
                <div class="opt-price pi-mono">₹{{ test.variant_a.price }}</div>
                <div class="rev-bar-track">
                  <div class="rev-bar-fill a" :style="{ width: `${barShare(test, 'A')}%` }"></div>
                </div>
                <div class="opt-stats pi-tabular">
                  <div><span>Orders</span><strong>{{ test.variant_a.orders }} ({{ test.variant_a.days_observed }}d)</strong></div>
                  <div><span>Units</span><strong>{{ test.variant_a.units_sold }}</strong></div>
                  <div><span>Revenue</span><strong>₹{{ Number(test.variant_a.total_revenue || 0).toLocaleString('en-IN') }}</strong></div>
                  <div><span>Avg / day</span><strong>₹{{ Number(test.variant_a.avg_daily_revenue || 0).toLocaleString('en-IN') }}</strong></div>
                </div>
              </div>

              <!-- Option B -->
              <div class="opt-cell" :class="{ live: test.active_variant === 'B' && test.status === 'running', winner: test.winner === 'B' }">
                <div class="opt-top">
                  <span class="opt-label">Option B · Challenger</span>
                  <span v-if="test.active_variant === 'B' && test.status === 'running'" class="live-chip">LIVE</span>
                  <span v-if="test.winner === 'B'" class="win-chip">WINNER</span>
                </div>
                <div class="opt-price pi-mono">₹{{ test.variant_b.price }}</div>
                <div class="rev-bar-track">
                  <div class="rev-bar-fill b" :style="{ width: `${barShare(test, 'B')}%` }"></div>
                </div>
                <div class="opt-stats pi-tabular">
                  <div><span>Orders</span><strong>{{ test.variant_b.orders }} ({{ test.variant_b.days_observed }}d)</strong></div>
                  <div><span>Units</span><strong>{{ test.variant_b.units_sold }}</strong></div>
                  <div><span>Revenue</span><strong>₹{{ Number(test.variant_b.total_revenue || 0).toLocaleString('en-IN') }}</strong></div>
                  <div><span>Avg / day</span><strong>₹{{ Number(test.variant_b.avg_daily_revenue || 0).toLocaleString('en-IN') }}</strong></div>
                </div>
              </div>

              <!-- Lift Summary -->
              <div class="lift-cell">
                <span class="opt-label">Option B Lift</span>
                <div class="lift-val pi-mono" :class="{ pos: test.lift_pct > 0, neg: test.lift_pct < 0 }">
                  {{ test.lift_pct > 0 ? '+' : '' }}{{ test.lift_pct }}%
                </div>
                <p class="lift-note">
                  <template v-if="test.recommended_winner === 'A' || test.recommended_winner === 'B'">
                    Recommended: <strong>Option {{ test.recommended_winner }}</strong>
                  </template>
                  <template v-else-if="test.recommended_winner === 'need_more_data'">
                    Collect at least 2 days on each price
                  </template>
                  <template v-else>
                    No clear winner yet — keep running
                  </template>
                </p>
              </div>
            </div>
          </article>
        </Motion>
      </div>
    </n-spin>

    <!-- Create Modal -->
    <n-modal v-model:show="showModal" preset="card" title="New Price Experiment" style="width: 500px">
      <n-form label-placement="top">
        <n-form-item label="Experiment Name" show-require-mark>
          <n-input v-model:value="form.name" placeholder="e.g. Espresso Spring Price Test" />
        </n-form-item>
        <n-form-item label="Product" show-require-mark>
          <n-select
            v-model:value="form.product_id"
            :options="productOptions"
            placeholder="Select product"
            @update:value="onProductSelect"
          />
        </n-form-item>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px">
          <n-form-item label="Option A Price (₹)" show-require-mark>
            <n-input-number v-model:value="form.variant_a_price" :min="0.01" style="width: 100%" />
          </n-form-item>
          <n-form-item label="Option B Price (₹)" show-require-mark>
            <n-input-number v-model:value="form.variant_b_price" :min="0.01" style="width: 100%" />
          </n-form-item>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px">
          <n-form-item label="Start Live With" show-require-mark>
            <n-select
              v-model:value="form.active_variant"
              :options="[
                { label: 'Option A (Baseline)', value: 'A' },
                { label: 'Option B (Challenger)', value: 'B' },
              ]"
            />
          </n-form-item>
          <n-form-item label="Success Goal" show-require-mark>
            <n-select
              v-model:value="form.target_metric"
              :options="[
                { label: 'Daily Revenue', value: 'revenue' },
                { label: 'Daily Profit', value: 'profit' },
                { label: 'Daily Units Sold', value: 'units' },
              ]"
            />
          </n-form-item>
        </div>
        <n-form-item label="Start Date" show-require-mark>
          <n-input v-model:value="form.start_date" placeholder="YYYY-MM-DD" />
        </n-form-item>
      </n-form>
      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 10px">
          <n-button @click="showModal = false">Cancel</n-button>
          <n-button type="primary" :loading="saving" @click="submitCreate">Launch Experiment</n-button>
        </div>
      </template>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import { FlaskConical, Plus, RefreshCw } from 'lucide-vue-next'
import { NButton, NForm, NFormItem, NInput, NInputNumber, NModal, NSelect, NSpin } from 'naive-ui'
import { useABTestsStore } from '@/stores/abTests'
import { useAuthStore } from '@/stores/auth'
import { useProductsStore } from '@/stores/products'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'

const abStore = useABTestsStore()
const authStore = useAuthStore()
const productsStore = useProductsStore()

const showModal = ref(false)
const saving = ref(false)

const form = ref({
  product_id: null,
  name: '',
  variant_a_price: 20,
  variant_b_price: 24,
  active_variant: 'A',
  target_metric: 'revenue',
  start_date: new Date().toISOString().slice(0, 10),
  apply_active_price: true,
})

const tests = computed(() => abStore.tests)
const productOptions = computed(() =>
  productsStore.products.map((p) => ({
    label: `${p.product_name} (${p.product_id}) — ₹${p.base_price ?? '—'}`,
    value: p.product_id,
  }))
)

function formatGoal(metric) {
  if (authStore.isEmployee && metric === 'profit') return 'Revenue'
  return { revenue: 'Daily Revenue', profit: 'Daily Profit', units: 'Units Sold' }[metric] || metric
}

function barShare(test, side) {
  const a = Number(test.variant_a?.avg_daily_revenue || 0)
  const b = Number(test.variant_b?.avg_daily_revenue || 0)
  const max = Math.max(a, b, 1)
  const val = side === 'A' ? a : b
  return Math.max(8, Math.round((val / max) * 100))
}

const kpiItems = computed(() => {
  const all = tests.value.length
  const running = tests.value.filter((t) => t.status === 'running').length
  const winners = tests.value.filter((t) => t.is_significant).length
  const completed = tests.value.filter((t) => t.status === 'completed').length
  return [
    { label: 'Total Experiments', value: String(all), sub: 'Created in workspace' },
    { label: 'Currently Running', value: String(running), tone: running > 0 ? 'pos' : 'neutral', sub: 'Measuring live orders' },
    { label: 'Clear Winners', value: String(winners), badge: winners > 0 ? '95%+ conf.' : null, tone: winners > 0 ? 'pos' : 'neutral', sub: 'Proven price lift' },
    { label: 'Concluded', value: String(completed), sub: 'Completed rollouts' },
  ]
})

function onProductSelect(productId) {
  const prod = productsStore.products.find((p) => p.product_id === productId)
  if (prod && prod.base_price) {
    form.value.variant_a_price = prod.base_price
    form.value.variant_b_price = Number((prod.base_price * 1.1).toFixed(2))
    if (!form.value.name) form.value.name = `${prod.product_name} Price Experiment`
  }
}

function openCreateModal() {
  if (productsStore.products.length && !form.value.product_id) {
    const first = productsStore.products[0]
    form.value.product_id = first.product_id
    onProductSelect(first.product_id)
  }
  showModal.value = true
}

async function loadData() {
  try {
    await Promise.all([abStore.fetchTests(), productsStore.fetchProducts()])
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to load experiments')
  }
}

async function submitCreate() {
  if (!form.value.product_id || !form.value.name.trim()) {
    toast.error('Select a product and enter an experiment name.')
    return
  }
  saving.value = true
  try {
    await abStore.createTest(form.value)
    showModal.value = false
    toast.success('Price experiment launched')
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to create experiment')
  } finally {
    saving.value = false
  }
}

async function handleSwitch(test) {
  const next = test.active_variant === 'A' ? 'B' : 'A'
  try {
    await abStore.switchVariant(test.id, next, true)
    toast.success(`Switched ${test.product_name} live price to Option ${next}`)
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to switch option')
  }
}

async function handleComplete(test) {
  try {
    const res = await abStore.completeTest(test.id, null, true)
    toast.success(`Experiment concluded — Winner: Option ${res.winner}`)
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to conclude experiment')
  }
}

async function handleDelete(id) {
  try {
    await abStore.deleteTest(id)
    toast.success('Experiment deleted')
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to delete experiment')
  }
}

onMounted(loadData)
</script>

<style scoped>
.empty-box {
  padding: 56px 24px;
  text-align: center;
}

.empty-ico {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  margin: 0 auto 12px;
}

.empty-box h3 {
  font-size: 16px;
  margin-bottom: 6px;
}

.empty-box p {
  color: var(--ink-3);
  max-width: 460px;
  margin: 0 auto;
}

.exp-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.exp-card {
  padding: 20px 24px;
}

.exp-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.exp-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.exp-title-row h3 {
  font-size: 16px;
  font-weight: 700;
}

.status-pill,
.conf-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-2);
}

.status-pill.running {
  background: var(--info-soft);
  border-color: rgba(96, 165, 250, 0.28);
  color: var(--info);
}

.status-pill.completed,
.conf-pill.pos {
  background: var(--pos-soft);
  border-color: var(--brand-border);
  color: var(--pos);
}

.exp-meta {
  margin-top: 6px;
  font-size: 12.5px;
  color: var(--ink-3);
}

.exp-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.exp-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 220px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.opt-cell,
.lift-cell {
  padding: 16px 18px;
  background: var(--bg-subtle);
  border-right: 1px solid var(--hairline);
}

.lift-cell {
  border-right: 0;
  background: var(--surface);
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.opt-cell.live {
  background: var(--surface);
}

.opt-cell.winner {
  background: var(--brand-soft);
}

.opt-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
}

.opt-label {
  font-size: 11px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-3);
}

.live-chip,
.win-chip {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
}

.live-chip {
  background: var(--info-soft);
  color: var(--info);
}

.win-chip {
  background: var(--brand-solid);
  color: #ffffff;
}

.opt-price {
  font-size: 24px;
  font-weight: 700;
  color: var(--ink);
  margin-bottom: 10px;
}

.rev-bar-track {
  height: 5px;
  border-radius: 999px;
  background: var(--bg-canvas);
  border: 1px solid var(--hairline);
  overflow: hidden;
  margin-bottom: 12px;
}

.rev-bar-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.35s ease;
}

.rev-bar-fill.a {
  background: var(--accent-indigo);
}

.rev-bar-fill.b {
  background: var(--brand);
}

.opt-stats {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  font-size: 12px;
}

.opt-stats span {
  display: block;
  font-size: 11px;
  color: var(--ink-3);
}

.opt-stats strong {
  color: var(--ink);
}

.lift-val {
  font-size: 30px;
  font-weight: 700;
  color: var(--ink);
  margin: 6px 0;
}

.lift-val.pos {
  color: var(--pos);
}

.lift-val.neg {
  color: var(--danger);
}

.lift-note {
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.45;
}

@media (max-width: 900px) {
  .exp-grid {
    grid-template-columns: 1fr;
  }
  .opt-cell {
    border-right: 0;
    border-bottom: 1px solid var(--hairline);
  }
}
</style>
