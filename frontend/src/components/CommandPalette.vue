<template>
  <Teleport to="body">
    <Transition name="cmd-fade">
      <div v-if="uiStore.commandOpen" class="cmd-overlay" @mousedown.self="close">
        <div class="cmd-dialog pi-surface" role="dialog" aria-label="Command palette">
          <div class="cmd-search-row">
            <Search :size="17" class="cmd-search-icon" />
            <input
              ref="inputRef"
              v-model="query"
              class="cmd-input"
              placeholder="Jump to page, search SKUs, or trigger an action…"
              @keydown.down.prevent="move(1)"
              @keydown.up.prevent="move(-1)"
              @keydown.enter.prevent="runSelected"
              @keydown.esc.prevent="close"
            />
            <kbd class="cmd-kbd">ESC</kbd>
          </div>

          <div class="cmd-list">
            <div v-if="!filteredItems.length" class="cmd-empty">
              No matching commands or products for "{{ query }}"
            </div>

            <template v-else>
              <button
                v-for="(item, idx) in filteredItems"
                :key="item.id"
                class="cmd-item"
                :class="{ active: idx === selectedIdx }"
                @mouseenter="selectedIdx = idx"
                @click="execute(item)"
              >
                <component :is="item.icon" :size="16" class="cmd-item-icon" />
                <div class="cmd-item-body">
                  <span class="cmd-item-title">{{ item.title }}</span>
                  <span v-if="item.sub" class="cmd-item-sub">{{ item.sub }}</span>
                </div>
                <span class="cmd-item-group">{{ item.group }}</span>
              </button>
            </template>
          </div>

          <div class="cmd-foot">
            <span><kbd>↑↓</kbd> Navigate</span>
            <span><kbd>↵</kbd> Select</span>
            <span><kbd>⌘J</kbd> AI Advisor</span>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { toast } from 'vue-sonner'
import {
  Boxes,
  Compass,
  FileSpreadsheet,
  FlaskConical,
  LayoutDashboard,
  Moon,
  Package,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Search,
  Sun,
  TrendingUp,
  Users,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useProductsStore } from '@/stores/products'
import { useTrainingStore } from '@/stores/training'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const authStore = useAuthStore()
const productsStore = useProductsStore()
const trainingStore = useTrainingStore()
const uiStore = useUiStore()

const query = ref('')
const selectedIdx = ref(0)
const inputRef = ref(null)

const latestJobId = computed(() => {
  const completed = trainingStore.jobs?.find((j) => j.status === 'completed')
  return completed?.unique_id || null
})

const allItems = computed(() => {
  const items = [
    {
      id: 'act-advisor',
      title: 'Ask Yukti AI Advisor',
      sub: 'Open slide-over copilot from anywhere',
      group: 'Action',
      icon: Sparkles,
      run: () => { uiStore.advisorOpen = true },
    },
    {
      id: 'act-theme',
      title: uiStore.isDark ? 'Switch to Light Theme' : 'Switch to Midnight Dark Theme',
      sub: 'Toggle workspace appearance',
      group: 'Appearance',
      icon: uiStore.isDark ? Sun : Moon,
      run: () => {
        uiStore.toggleTheme()
        toast.success(`Switched to ${uiStore.isDark ? 'Midnight Dark' : 'Daylight'} theme`)
      },
    },
    {
      id: 'nav-dash',
      title: 'Go to Overview',
      sub: 'Intelligence feed, revenue pulse & forecast status',
      group: 'Navigation',
      icon: LayoutDashboard,
      run: () => router.push('/dashboard'),
    },
    {
      id: 'nav-lab',
      title: 'Open Decision Lab & Retention Watch',
      sub: 'What-if price/cost/promo simulator & overdue repeat buyers',
      group: 'Intelligence',
      icon: Compass,
      run: () => router.push('/decision-lab'),
    },
  ]

  if (latestJobId.value) {
    items.push({
      id: 'nav-insights',
      title: 'Open Price Insights & Simulator',
      sub: 'Interactive price slider & demand curves',
      group: 'Navigation',
      icon: TrendingUp,
      run: () => router.push({ name: 'predictions', params: { uniqueId: latestJobId.value } }),
    })
  }

  items.push(
    { id: 'nav-products', title: 'Product Catalog', sub: 'Base prices, limits & lead times', group: 'Navigation', icon: Package, run: () => router.push('/products') },
    { id: 'nav-orders', title: 'Sales & Orders', sub: 'Import CSVs, orders & calendar', group: 'Navigation', icon: ShoppingBag, run: () => router.push('/orders') },
    { id: 'nav-inv', title: 'Inventory Health', sub: 'Days of stock left & restock quantities', group: 'Navigation', icon: Boxes, run: () => router.push('/inventory') },
    { id: 'nav-ab', title: 'Price Experiments', sub: 'Compare Option A vs Option B', group: 'Navigation', icon: FlaskConical, run: () => router.push('/ab-tests') },
    { id: 'nav-reports', title: 'Executive Reports', sub: 'Preview summaries & export PDFs', group: 'Navigation', icon: FileSpreadsheet, run: () => router.push('/reports') }
  )

  if (authStore.canManage) {
    items.push({
      id: 'nav-team',
      title: 'Team & Permissions',
      sub: 'Add or remove workspace staff',
      group: 'Navigation',
      icon: Users,
      run: () => router.push('/team'),
    })
  }

  if (authStore.isAdmin) {
    items.push({
      id: 'nav-admin',
      title: 'Platform Admin Console',
      sub: 'Provision pilot workspaces, inspect jobs & runtime health',
      group: 'Platform',
      icon: ShieldCheck,
      run: () => router.push('/admin'),
    })
  }

  for (const p of productsStore.products.slice(0, 25)) {
    items.push({
      id: `sku-${p.product_id}`,
      title: `${p.product_name} (${p.product_id})`,
      sub: `$${p.base_price ?? '—'} · ${p.stock_on_hand ?? 0} in stock`,
      group: 'Product',
      icon: Package,
      run: () => router.push('/products'),
    })
  }

  return items
})

const filteredItems = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return allItems.value.slice(0, 10)
  return allItems.value.filter(
    (i) =>
      i.title.toLowerCase().includes(q) ||
      (i.sub && i.sub.toLowerCase().includes(q)) ||
      i.group.toLowerCase().includes(q)
  ).slice(0, 12)
})

watch(query, () => {
  selectedIdx.value = 0
})

watch(
  () => uiStore.commandOpen,
  async (open) => {
    if (open) {
      query.value = ''
      selectedIdx.value = 0
      if (!productsStore.products.length && authStore.isAuthenticated) {
        productsStore.fetchProducts().catch(() => {})
      }
      await nextTick()
      inputRef.value?.focus()
    }
  }
)

function close() {
  uiStore.commandOpen = false
}

function move(delta) {
  const len = filteredItems.value.length
  if (!len) return
  selectedIdx.value = (selectedIdx.value + delta + len) % len
}

function execute(item) {
  close()
  item.run()
}

function runSelected() {
  const item = filteredItems.value[selectedIdx.value]
  if (item) execute(item)
}

function onKeydown(e) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    if (!authStore.isAuthenticated) return
    e.preventDefault()
    uiStore.commandOpen = !uiStore.commandOpen
  } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'j') {
    if (!authStore.isAuthenticated) return
    e.preventDefault()
    uiStore.advisorOpen = !uiStore.advisorOpen
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<style scoped>
.cmd-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: rgba(5, 7, 12, 0.62);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 11vh 16px 24px;
}

.cmd-dialog {
  width: min(100%, 580px);
  border-radius: 16px;
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-lg);
  overflow: hidden;
}

.cmd-search-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--hairline);
}

.cmd-search-icon {
  color: var(--ink-3);
  flex-shrink: 0;
}

.cmd-input {
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-size: 14.5px;
  outline: none;
}

.cmd-kbd {
  font-family: var(--font-mono);
  font-size: 10.5px;
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-3);
}

.cmd-list {
  max-height: 360px;
  overflow-y: auto;
  padding: 8px;
}

.cmd-empty {
  padding: 28px 16px;
  text-align: center;
  color: var(--ink-3);
  font-size: 13px;
}

.cmd-item {
  width: 100%;
  border: 0;
  background: transparent;
  padding: 9px 12px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  text-align: left;
  color: var(--ink);
}

.cmd-item.active {
  background: var(--brand-soft);
}

.cmd-item-icon {
  color: var(--ink-3);
  flex-shrink: 0;
}

.cmd-item.active .cmd-item-icon {
  color: var(--brand);
}

.cmd-item-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.cmd-item-title {
  font-size: 13px;
  font-weight: 600;
}

.cmd-item-sub {
  font-size: 11.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.cmd-item-group {
  font-size: 10.5px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-4);
}

.cmd-foot {
  padding: 9px 16px;
  border-top: 1px solid var(--hairline);
  background: var(--bg-subtle);
  display: flex;
  gap: 16px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.cmd-foot kbd {
  font-family: var(--font-mono);
  font-size: 10.5px;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  margin-right: 4px;
}

.cmd-fade-enter-active,
.cmd-fade-leave-active {
  transition: opacity 0.14s ease;
}
.cmd-fade-enter-from,
.cmd-fade-leave-to {
  opacity: 0;
}
</style>
