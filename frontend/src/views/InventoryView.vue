<template>
  <AppShell
    section="Inventory"
    title="Inventory Health"
    subtitle="Monitor stock runway, reorder alerts, suggested order sizes, and stock-aware pricing."
  >
    <template #actions>
      <n-button secondary @click="loadInventory">
        <template #icon><RefreshCw :size="14" /></template>
        Refresh
      </n-button>
      <n-button v-if="authStore.canManage" type="primary" @click="router.push('/products')">
        <template #icon><Package :size="14" /></template>
        Manage Catalog
      </n-button>
    </template>

    <KpiStrip :items="kpiItems" />

    <div v-if="!hasForecast && items.length" class="pi-banner warn">
      <span>Run a price forecast from Overview to unlock days-of-stock runway bars and stock-aware prices.</span>
      <n-button v-if="authStore.canManage" size="small" @click="router.push('/dashboard')">Go to Overview</n-button>
    </div>

    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28 }"
    >
      <div class="pi-surface">
        <div class="filter-bar">
          <div class="filter-pills">
            <button
              v-for="f in filters"
              :key="f.value"
              class="filter-pill"
              :class="{ active: statusFilter === f.value }"
              @click="statusFilter = f.value"
            >
              {{ f.label }}
              <span class="filter-count pi-mono">{{ f.count }}</span>
            </button>
          </div>
        </div>

        <n-data-table
          :columns="columns"
          :data="filteredItems"
          :loading="loading"
          :bordered="false"
          :striped="true"
          :pagination="{ pageSize: 15 }"
        />
      </div>
    </Motion>

    <n-modal v-model:show="showRestockModal" preset="card" :title="`Restock ${restockTarget?.product_name || ''}`" style="width: 420px">
      <n-form label-placement="top">
        <p style="font-size: 13px; color: var(--ink-2); margin: 0 0 14px">
          Current stock: <strong class="pi-mono">{{ restockTarget?.stock_on_hand ?? 0 }}</strong> ·
          Suggested order: <strong class="pi-mono">{{ restockTarget?.recommended_order_qty ?? '—' }}</strong>
        </p>
        <n-form-item label="Units Received" show-require-mark>
          <n-input-number v-model:value="restockQty" :min="1" style="width: 100%" />
        </n-form-item>
      </n-form>
      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 10px">
          <n-button @click="showRestockModal = false">Cancel</n-button>
          <n-button type="primary" :loading="saving" @click="submitRestock">Confirm Restock</n-button>
        </div>
      </template>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { computed, ref, onMounted, h } from 'vue'
import { useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import { Package, RefreshCw } from 'lucide-vue-next'
import { NButton, NDataTable, NForm, NFormItem, NInputNumber, NModal, NTag } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useProductsStore } from '@/stores/products'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'

const router = useRouter()
const authStore = useAuthStore()
const productsStore = useProductsStore()

const items = ref([])
const hasForecast = ref(false)
const loading = ref(true)
const saving = ref(false)
const statusFilter = ref('all')
const showRestockModal = ref(false)
const restockTarget = ref(null)
const restockQty = ref(10)

const statusMeta = {
  stockout_risk: { label: 'Stockout Risk', type: 'error', color: 'var(--danger)' },
  reorder_now: { label: 'Reorder Now', type: 'warning', color: 'var(--warn)' },
  overstock: { label: 'Overstock', type: 'info', color: 'var(--info)' },
  healthy: { label: 'Healthy', type: 'success', color: 'var(--brand)' },
  unforecasted: { label: 'Needs Forecast', type: 'default', color: 'var(--ink-4)' },
}

function countByStatus(status) {
  return items.value.filter((i) => i.stock_status === status).length
}

const kpiItems = computed(() => [
  { label: 'Tracked SKUs', value: String(items.value.length), sub: 'Monitored catalog items' },
  {
    label: 'Stockout Risk',
    value: String(countByStatus('stockout_risk')),
    tone: countByStatus('stockout_risk') > 0 ? 'danger' : 'neutral',
    badge: countByStatus('stockout_risk') > 0 ? 'Urgent' : 'Clear',
    sub: 'Cover shorter than lead time',
  },
  {
    label: 'Reorder Now',
    value: String(countByStatus('reorder_now')),
    tone: countByStatus('reorder_now') > 0 ? 'warn' : 'neutral',
    sub: 'At or below reorder point',
  },
  {
    label: 'Healthy Stock',
    value: String(countByStatus('healthy')),
    tone: 'pos',
    sub: `${countByStatus('overstock')} overstocked`,
  },
])

const filters = computed(() => [
  { label: 'All Items', value: 'all', count: items.value.length },
  {
    label: 'Needs Restock',
    value: 'attention',
    count: countByStatus('stockout_risk') + countByStatus('reorder_now'),
  },
  { label: 'Healthy', value: 'healthy', count: countByStatus('healthy') },
  { label: 'Overstock', value: 'overstock', count: countByStatus('overstock') },
])

const filteredItems = computed(() => {
  if (statusFilter.value === 'all') return items.value
  if (statusFilter.value === 'attention') {
    return items.value.filter((i) => i.stock_status === 'stockout_risk' || i.stock_status === 'reorder_now')
  }
  return items.value.filter((i) => i.stock_status === statusFilter.value)
})

const columns = computed(() => [
  {
    title: 'Product',
    key: 'product_id',
    render: (r) => h('div', { style: 'display:flex;flex-direction:column;gap:3px' }, [
      h('strong', { style: 'font-weight:600;color:var(--ink)' }, r.product_name),
      h('span', { class: 'pi-sku-pill', style: 'width:fit-content' }, r.product_id),
    ]),
  },
  {
    title: 'Status',
    key: 'stock_status',
    render: (r) => {
      const m = statusMeta[r.stock_status] || statusMeta.unforecasted
      return h(NTag, { type: m.type, size: 'small', round: true }, { default: () => m.label })
    },
  },
  {
    title: 'On Hand',
    key: 'stock_on_hand',
    render: (r) => h('strong', { class: 'pi-mono' }, r.stock_on_hand ?? 0),
  },
  {
    title: 'Stock Runway',
    key: 'days_of_cover',
    width: 175,
    render: (r) => {
      if (r.days_of_cover == null) return h('span', { style: 'color:var(--ink-4)' }, '—')
      const m = statusMeta[r.stock_status] || statusMeta.healthy
      const pct = Math.max(6, Math.min(100, Math.round((r.days_of_cover / 30) * 100)))
      return h('div', { style: 'display:flex;flex-direction:column;gap:5px;width:145px' }, [
        h('div', { style: 'display:flex;justify-content:space-between;font-size:11.5px' }, [
          h('strong', { class: 'pi-mono', style: 'color:var(--ink)' }, `${r.days_of_cover} days`),
          h('span', { style: 'color:var(--ink-3)' }, r.avg_daily_demand ? `${r.avg_daily_demand}/d` : ''),
        ]),
        h('div', {
          style: 'height:5px;width:100%;border-radius:999px;background:var(--bg-subtle);overflow:hidden;border:1px solid var(--hairline)',
        }, [
          h('div', {
            style: `height:100%;width:${pct}%;background:${m.color};border-radius:999px;transition:width 0.3s ease`,
          }),
        ]),
      ])
    },
  },
  { title: 'Reorder Point', key: 'reorder_point', render: (r) => h('span', { class: 'pi-mono' }, r.reorder_point ?? '—') },
  {
    title: 'Suggested Order',
    key: 'recommended_order_qty',
    render: (r) => r.recommended_order_qty > 0
      ? h('strong', { class: 'pi-mono', style: 'color:var(--brand)' }, `+${r.recommended_order_qty} units`)
      : h('span', { style: 'color:var(--ink-4)' }, '—'),
  },
  {
    title: 'Stock-Safe Price',
    key: 'inventory_adjusted_price',
    render: (r) => {
      if (r.inventory_adjusted_price == null) return '—'
      const changed = r.base_optimal_price != null && r.inventory_adjusted_price !== r.base_optimal_price
      return h('div', { title: r.price_action_note || '' }, [
        h('strong', { class: 'pi-mono' }, `$${r.inventory_adjusted_price}`),
        changed ? h('div', { style: 'font-size:11px;color:var(--warn)' }, `Standard: $${r.base_optimal_price}`) : null,
      ])
    },
  },
  {
    title: '',
    key: 'actions',
    align: 'right',
    render: (r) => h('div', { style: 'display:flex;justify-content:flex-end;gap:6px' }, [
      h(NButton, { size: 'tiny', secondary: true, onClick: () => openRestock(r) }, { default: () => 'Restock' }),
      authStore.canManage && r.inventory_adjusted_price != null
        ? h(NButton, { size: 'tiny', type: 'primary', secondary: true, onClick: () => applyPrice(r) }, { default: () => 'Apply Price' })
        : null,
    ]),
  },
])

async function loadInventory() {
  loading.value = true
  try {
    const res = await productsStore.fetchInventorySummary()
    hasForecast.value = res.has_forecast
    items.value = res.items || []
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to load inventory health')
  } finally {
    loading.value = false
  }
}

function openRestock(row) {
  restockTarget.value = row
  restockQty.value = row.recommended_order_qty > 0 ? row.recommended_order_qty : 25
  showRestockModal.value = true
}

async function submitRestock() {
  if (!restockTarget.value) return
  saving.value = true
  try {
    await productsStore.restockProduct(restockTarget.value.product_id, restockQty.value)
    toast.success(`Added ${restockQty.value} units to ${restockTarget.value.product_name}`)
    showRestockModal.value = false
    await loadInventory()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to restock product')
  } finally {
    saving.value = false
  }
}

async function applyPrice(row) {
  try {
    await productsStore.applyRecommendedPrice(row.product_id, row.inventory_adjusted_price)
    toast.success(`Updated ${row.product_name} price to $${row.inventory_adjusted_price}`)
    await loadInventory()
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Failed to apply price')
  }
}

onMounted(loadInventory)
</script>

<style scoped>
.filter-bar {
  padding: 12px 16px;
  border-bottom: 1px solid var(--hairline);
}

.filter-pills {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.filter-pill {
  height: 32px;
  padding: 0 12px;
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
  transition: all 0.14s ease;
}

.filter-pill:hover {
  background: var(--bg-subtle);
  color: var(--ink);
}

.filter-pill.active {
  background: var(--bg-subtle);
  border-color: var(--brand-border);
  color: var(--ink);
  font-weight: 650;
}

.filter-count {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--surface-raised);
  color: var(--ink-3);
}
</style>
