<template>
  <AppShell
    section="Catalog"
    title="Product Catalog"
    subtitle="Manage base prices, minimum and maximum price limits, stock levels, and supplier lead times."
  >
    <template #actions>
      <n-input
        v-model:value="search"
        placeholder="Search SKU or product…"
        clearable
        style="width: 230px"
      >
        <template #prefix><Search :size="14" style="color: var(--ink-3)" /></template>
      </n-input>
      <n-button v-if="authStore.canManage" type="primary" @click="openNew">
        <template #icon><Plus :size="15" /></template>
        Add Product
      </n-button>
    </template>

    <KpiStrip :items="kpiItems" />

    <!-- Pricing Goal Bar -->
    <div v-if="authStore.canManage" class="goal-bar pi-surface">
      <div class="goal-left">
        <div class="goal-ico"><Sliders :size="16" /></div>
        <div>
          <strong class="goal-title">Catalog Optimization Goal</strong>
          <span class="goal-sub">Choose what Yukti optimizes for when recommending prices across your catalog.</span>
        </div>
      </div>
      <div class="seg-group">
        <button
          v-for="opt in [
            { value: 'revenue', label: 'Maximize Revenue' },
            { value: 'profit', label: 'Maximize Profit' },
            { value: 'units', label: 'Maximize Volume' },
          ]"
          :key="opt.value"
          class="seg-btn"
          :class="{ active: objective === opt.value }"
          @click="updateObjective(opt.value)"
        >
          {{ opt.label }}
        </button>
      </div>
    </div>

    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28 }"
    >
      <div class="pi-surface">
        <n-data-table
          :columns="columns"
          :data="filteredProducts"
          :pagination="{ pageSize: 12 }"
          :bordered="false"
          :striped="true"
        />
        <div v-if="products.length === 0" class="empty-catalog">
          <p class="empty-title">Your catalog is empty</p>
          <p class="empty-sub">Add products with base prices and optional min/max limits to get started.</p>
          <n-button v-if="authStore.canManage" type="primary" size="small" style="margin-top: 12px" @click="openNew">
            + Add First Product
          </n-button>
        </div>
      </div>
    </Motion>

    <!-- Add/Edit Modal -->
    <n-modal v-model:show="showModal" preset="card" :title="editingId ? 'Edit Product' : 'Add Product'" style="width: 580px">
      <n-form :model="form" label-placement="top">
        <n-grid :cols="2" :x-gap="14">
          <n-form-item-gi label="SKU / Product ID" show-require-mark>
            <n-input v-model:value="form.product_id" :disabled="!!editingId" placeholder="e.g. P001" />
          </n-form-item-gi>
          <n-form-item-gi label="Product Name" show-require-mark>
            <n-input v-model:value="form.product_name" placeholder="e.g. Espresso Beans 1kg" />
          </n-form-item-gi>
          <n-form-item-gi label="Category">
            <n-input v-model:value="form.category" placeholder="e.g. Coffee" />
          </n-form-item-gi>
          <n-form-item-gi label="Base Price (₹)">
            <n-input-number v-model:value="form.base_price" :min="0" :step="0.01" placeholder="499.00" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Unit Cost (₹)">
            <n-input-number v-model:value="form.cost" :min="0" :step="0.01" placeholder="250.00" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Stock on Hand">
            <n-input-number v-model:value="form.stock_on_hand" :min="0" placeholder="100" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Minimum Price Limit (₹)">
            <n-input-number v-model:value="form.min_price" :min="0" :step="0.01" placeholder="Optional floor" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Maximum Price Limit (₹)">
            <n-input-number v-model:value="form.max_price" :min="0" :step="0.01" placeholder="Optional ceiling" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Supplier Lead Time (days)">
            <n-input-number v-model:value="form.lead_time_days" :min="1" :max="365" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Target Stock Availability (0.50–0.99)">
            <n-input-number v-model:value="form.service_level" :min="0.5" :max="0.999" :step="0.01" style="width: 100%" />
          </n-form-item-gi>
        </n-grid>
        <n-alert v-if="formError" type="error" style="margin-top: 8px">{{ formError }}</n-alert>
      </n-form>
      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 10px">
          <n-button @click="showModal = false">Cancel</n-button>
          <n-button type="primary" @click="saveProduct">{{ editingId ? 'Save Changes' : 'Add Product' }}</n-button>
        </div>
      </template>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { computed, ref, onMounted, h } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import { Plus, Search, Sliders } from 'lucide-vue-next'
import {
  NAlert,
  NButton,
  NDataTable,
  NForm,
  NFormItemGi,
  NGrid,
  NInput,
  NInputNumber,
  NModal,
  NPopconfirm,
} from 'naive-ui'
import { useProductsStore } from '@/stores/products'
import { useAuthStore } from '@/stores/auth'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'
import api from '@/services/api'

const productsStore = useProductsStore()
const authStore = useAuthStore()

const products = ref([])
const search = ref('')
const showModal = ref(false)
const editingId = ref(null)
const formError = ref(null)
const objective = ref('revenue')

const blankForm = () => ({
  product_id: '',
  product_name: '',
  category: '',
  base_price: null,
  cost: null,
  min_price: null,
  max_price: null,
  stock_on_hand: 0,
  lead_time_days: 7,
  service_level: 0.95,
})

const form = ref(blankForm())

const filteredProducts = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return products.value
  return products.value.filter(
    (p) =>
      p.product_id?.toLowerCase().includes(q) ||
      p.product_name?.toLowerCase().includes(q) ||
      p.category?.toLowerCase().includes(q)
  )
})

const kpiItems = computed(() => {
  const list = products.value
  const total = list.length
  const priced = list.filter((p) => p.base_price != null)
  const avgPrice = priced.length
    ? priced.reduce((s, p) => s + p.base_price, 0) / priced.length
    : 0
  const totalUnits = list.reduce((s, p) => s + (p.stock_on_hand ?? 0), 0)

  const items = [
    { label: 'Catalog Size', value: `${total} SKUs`, sub: 'Active products' },
    { label: 'Average Base Price', value: priced.length ? `₹${avgPrice.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—', sub: 'Across priced items' },
    { label: 'Units on Hand', value: totalUnits.toLocaleString('en-IN'), sub: 'Combined stock' },
  ]

  if (!authStore.isEmployee) {
    const withMargin = list.filter((p) => p.base_price > 0 && p.cost != null)
    const avgMargin = withMargin.length
      ? Math.round(withMargin.reduce((s, p) => s + ((p.base_price - p.cost) / p.base_price) * 100, 0) / withMargin.length)
      : null
    items.push({
      label: 'Avg. Gross Margin',
      value: avgMargin != null ? `${avgMargin}%` : '—',
      tone: avgMargin != null && avgMargin >= 30 ? 'pos' : 'neutral',
      sub: 'Based on unit cost',
    })
  } else {
    const categories = new Set(list.map((p) => p.category).filter(Boolean)).size
    items.push({ label: 'Categories', value: String(categories || 1), sub: 'Product groups' })
  }

  return items
})

const allColumns = [
  {
    title: 'SKU',
    key: 'product_id',
    width: 110,
    render: (row) => h('span', { class: 'pi-sku-pill' }, row.product_id),
  },
  {
    title: 'Product Name',
    key: 'product_name',
    render: (row) => h('div', { style: 'display:flex;flex-direction:column;gap:2px' }, [
      h('strong', { style: 'font-weight:600;color:var(--ink)' }, row.product_name),
      row.category ? h('span', { style: 'font-size:11px;color:var(--ink-3)' }, row.category) : null,
    ]),
  },
  {
    title: 'Base Price',
    key: 'base_price',
    render: (row) => h('strong', { class: 'pi-mono' }, row.base_price != null ? `₹${Number(row.base_price).toLocaleString('en-IN')}` : '—'),
  },
  {
    title: 'Min / Max Limits',
    key: 'limits',
    render: (row) => {
      if (row.min_price == null && row.max_price == null) return h('span', { style: 'color:var(--ink-4)' }, 'Open')
      return h('span', { class: 'pi-mono', style: 'font-size:12px;color:var(--ink-2)' }, `₹${row.min_price ?? '0'} – ₹${row.max_price ?? '∞'}`)
    },
  },
  {
    title: 'Unit Cost',
    key: 'cost',
    render: (row) => h('span', { class: 'pi-mono' }, row.cost != null ? `₹${Number(row.cost).toLocaleString('en-IN')}` : '—'),
  },
  {
    title: 'Gross Margin',
    key: 'margin',
    width: 150,
    render: (row) => {
      if (!row.base_price || row.cost == null) return '—'
      const margin = Math.round(((row.base_price - row.cost) / row.base_price) * 100)
      const clamped = Math.max(4, Math.min(100, margin))
      const barColor = margin >= 40 ? 'var(--brand)' : margin >= 20 ? 'var(--warn)' : 'var(--danger)'
      return h('div', { style: 'display:flex;flex-direction:column;gap:4px;width:120px' }, [
        h('span', { class: 'pi-mono', style: `font-size:12px;font-weight:600;color:${barColor}` }, `${margin}%`),
        h('div', { style: 'height:5px;border-radius:999px;background:var(--bg-subtle);border:1px solid var(--hairline);overflow:hidden' }, [
          h('div', { style: `height:100%;width:${clamped}%;background:${barColor};border-radius:999px` }),
        ]),
      ])
    },
  },
  { title: 'Stock', key: 'stock_on_hand', render: (row) => h('span', { class: 'pi-tabular' }, row.stock_on_hand ?? 0) },
  { title: 'Lead Time', key: 'lead_time_days', render: (row) => `${row.lead_time_days || 7}d` },
  {
    title: '',
    key: 'actions',
    align: 'right',
    render: (row) => h('div', { style: 'display:flex;justify-content:flex-end;gap:6px' }, [
      h(NButton, { size: 'tiny', secondary: true, onClick: () => editProduct(row) }, { default: () => 'Edit' }),
      h(NPopconfirm, { onPositiveClick: () => deleteProduct(row.product_id) }, {
        default: () => 'Delete this product?',
        trigger: () => h(NButton, { size: 'tiny', type: 'error', quaternary: true }, { default: () => 'Delete' }),
      }),
    ]),
  },
]

const columns = computed(() =>
  authStore.isEmployee
    ? allColumns.filter((c) => !['cost', 'margin', 'actions'].includes(c.key))
    : allColumns
)

onMounted(async () => {
  products.value = await productsStore.fetchProducts()
  if (authStore.user?.optimization_objective) {
    objective.value = authStore.user.optimization_objective
  }
})

function openNew() {
  editingId.value = null
  form.value = blankForm()
  formError.value = null
  showModal.value = true
}

function editProduct(row) {
  editingId.value = row.product_id
  form.value = {
    product_id: row.product_id,
    product_name: row.product_name,
    category: row.category || '',
    base_price: row.base_price,
    cost: row.cost,
    min_price: row.min_price,
    max_price: row.max_price,
    stock_on_hand: row.stock_on_hand ?? 0,
    lead_time_days: row.lead_time_days ?? 7,
    service_level: row.service_level ?? 0.95,
  }
  formError.value = null
  showModal.value = true
}

async function saveProduct() {
  formError.value = null
  if (!form.value.product_id || !form.value.product_name) {
    formError.value = 'Product ID and Name are required'
    return
  }
  if (form.value.min_price != null && form.value.max_price != null && form.value.min_price > form.value.max_price) {
    formError.value = 'Minimum price cannot exceed maximum price'
    return
  }
  try {
    if (editingId.value) {
      await productsStore.updateProduct(editingId.value, form.value)
      toast.success(`Updated ${form.value.product_name}`)
    } else {
      await productsStore.createProduct(form.value)
      toast.success(`Added ${form.value.product_name} to catalog`)
    }
    products.value = await productsStore.fetchProducts()
    showModal.value = false
  } catch (err) {
    formError.value = err.response?.data?.detail || 'Failed to save product'
  }
}

async function deleteProduct(productId) {
  await productsStore.deleteProduct(productId)
  products.value = products.value.filter((p) => p.product_id !== productId)
  toast.success(`Removed ${productId} from catalog`)
}

async function updateObjective(val) {
  objective.value = val
  try {
    await api.put('/products/settings/objective', { objective: val })
    toast.success(`Catalog goal set to maximize ${val}`)
  } catch {
    toast.error('Failed to update pricing goal')
  }
}
</script>

<style scoped>
.goal-bar {
  padding: 14px 20px;
  margin-bottom: 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.goal-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.goal-ico {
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

.goal-title {
  display: block;
  font-size: 13.5px;
  color: var(--ink);
}

.goal-sub {
  font-size: 12px;
  color: var(--ink-3);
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
  padding: 5px 12px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.seg-btn:hover {
  color: var(--ink);
}

.seg-btn.active {
  background: var(--surface-raised);
  color: var(--brand);
  box-shadow: var(--shadow-xs);
}

.empty-catalog {
  padding: 48px 24px;
  text-align: center;
}

.empty-title {
  font-weight: 650;
  color: var(--ink);
}

.empty-sub {
  font-size: 12.5px;
  color: var(--ink-3);
  margin-top: 4px;
}
</style>
