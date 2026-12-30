<template>
  <AppShell
    section="Sales &amp; Orders"
    title="Sales &amp; Orders"
    subtitle="Record customer purchases, import messy Excel or CSV exports from Tally, Shopify, or Zoho, and mark holidays."
  >
    <template #actions>
      <n-button secondary @click="ordersStore.downloadTemplate()">
        <template #icon><Download :size="14" /></template>
        Sample CSV
      </n-button>
      <n-button secondary @click="toggleSmartImport">
        <template #icon><UploadCloud :size="14" /></template>
        Smart Import (.csv / .xlsx)
      </n-button>
      <n-button type="primary" @click="showOrderForm = true">
        <template #icon><Plus :size="15" /></template>
        New Order
      </n-button>
    </template>

    <KpiStrip :items="kpiItems" />

    <!-- SMART MESSY-FILE IMPORTER (CSV & EXCEL) -->
    <Motion
      v-if="showImport"
      :initial="{ opacity: 0, y: -8 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.22 }"
    >
      <section class="smart-import-card pi-surface-pad">
        <div class="pi-section-head" style="margin-bottom: 14px">
          <div>
            <div class="smart-eyebrow">SMART SPREADSHEET IMPORTER</div>
            <h2 class="pi-section-title">Import Excel or CSV Exports</h2>
            <p class="pi-section-sub">
              Drop exports from Tally, Shopify, Zoho, POS systems, or custom sheets. Yukti skips title banners and total rows, matches columns, and lets you verify totals before saving.
            </p>
          </div>
          <div style="display: flex; align-items: center; gap: 8px">
            <n-button v-if="importFile" size="small" secondary @click="resetImport">
              Choose Another File
            </n-button>
            <n-button text size="tiny" @click="showImport = false">Close</n-button>
          </div>
        </div>

        <!-- Step 1: Dropzone -->
        <div v-if="!importFile" class="smart-dropzone">
          <n-upload
            accept=".csv,.tsv,.xlsx,.xls"
            :default-upload="false"
            :show-file-list="false"
            @change="handleSmartFileSelect"
          >
            <n-upload-dragger class="yukti-dragger">
              <div class="dragger-inner">
                <div class="dragger-icon"><FileSpreadsheet :size="24" /></div>
                <strong>Click or drag a .xlsx, .xls, or .csv spreadsheet here</strong>
                <span>Auto-detects header rows, DD/MM vs MM/DD dates, Line Totals vs Unit Prices, and creates new catalog SKUs</span>
              </div>
            </n-upload-dragger>
          </n-upload>
        </div>

        <!-- Loading Preview -->
        <div v-else-if="previewLoading && !importPreview" class="smart-loading">
          <n-spin size="small" />
          <span>Inspecting <strong>{{ importFile.name }}</strong> — detecting header row, column meanings &amp; date format…</span>
        </div>

        <!-- Step 2: 5-Second Human Confirmation & Live Preview -->
        <div v-else-if="importPreview" class="smart-review">
          <!-- Detection Badges Bar -->
          <div class="detect-bar">
            <span class="detect-chip file">
              <FileSpreadsheet :size="13" />
              <strong>{{ importPreview.filename }}</strong>
              <em class="pi-mono">({{ importPreview.file_kind }})</em>
            </span>

            <span v-if="importPreview.matched_saved_profile" class="detect-chip saved">
              <CheckCircle2 :size="13" />
              Saved workspace format recognized
            </span>
            <span v-else class="detect-chip auto">
              <Sparkles :size="13" />
              Header detected on row {{ importPreview.header_row_number }}
            </span>

            <span
              v-if="importPreview.skipped_banner_rows > 0 || importPreview.skipped_summary_rows > 0"
              class="detect-chip muted"
            >
              Filtered {{ importPreview.skipped_banner_rows }} banner row(s) &amp; {{ importPreview.skipped_summary_rows }} total row(s)
            </span>

            <!-- Multi-Sheet Selector for Excel -->
            <div v-if="importPreview.available_sheets?.length > 1" class="sheet-picker">
              <span>Sheet:</span>
              <n-select
                v-model:value="selectedSheet"
                size="tiny"
                :options="importPreview.available_sheets.map((s) => ({ label: s, value: s }))"
                style="width: 170px"
                @update:value="refreshPreview"
              />
            </div>
          </div>

          <!-- Ambiguity Alerts -->
          <div v-if="importPreview.ambiguities?.length" class="ambiguity-list">
            <div v-for="(amb, idx) in importPreview.ambiguities" :key="idx" class="ambiguity-row">
              <AlertTriangle :size="14" class="amb-ico" />
              <span>{{ amb }}</span>
            </div>
          </div>

          <!-- Interactive Column Mapping Grid -->
          <div class="mapping-grid">
            <div class="map-field">
              <label>Product Name <span class="pi-req" aria-hidden="true">*</span> <span class="req-hint">(or SKU)</span></label>
              <n-select
                v-model:value="editableMapping.product_name"
                size="small"
                clearable
                placeholder="— None —"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>SKU / Item Code</label>
              <n-select
                v-model:value="editableMapping.product_id"
                size="small"
                clearable
                placeholder="Auto-match / generate"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Quantity <span class="pi-req" aria-hidden="true">*</span></label>
              <n-select
                v-model:value="editableMapping.quantity"
                size="small"
                clearable
                placeholder="Default: 1 unit"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <div class="map-label-row">
                <label>Price / Amount <span class="pi-req" aria-hidden="true">*</span></label>
                <div class="mini-toggle">
                  <button
                    type="button"
                    :class="{ active: editableMapping.price_mode === 'unit_price' }"
                    @click="setPriceMode('unit_price')"
                  >
                    Unit Price
                  </button>
                  <button
                    type="button"
                    :class="{ active: editableMapping.price_mode === 'line_total' }"
                    @click="setPriceMode('line_total')"
                  >
                    Line Total (÷Qty)
                  </button>
                </div>
              </div>
              <n-select
                v-model:value="editableMapping.price_value"
                size="small"
                clearable
                placeholder="Select price column"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <div class="map-label-row">
                <label>Order Date</label>
                <div class="mini-toggle">
                  <button
                    type="button"
                    :class="{ active: editableMapping.date_dayfirst }"
                    @click="setDateMode(true)"
                  >
                    DD/MM
                  </button>
                  <button
                    type="button"
                    :class="{ active: !editableMapping.date_dayfirst }"
                    @click="setDateMode(false)"
                  >
                    MM/DD
                  </button>
                </div>
              </div>
              <n-select
                v-model:value="editableMapping.order_time"
                size="small"
                clearable
                placeholder="Today if omitted"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Invoice / Order #</label>
              <n-select
                v-model:value="editableMapping.invoice_id"
                size="small"
                clearable
                placeholder="Group by customer + date"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Customer / Party Name</label>
              <n-select
                v-model:value="editableMapping.customer_name"
                size="small"
                clearable
                placeholder="— Optional —"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Customer Mobile</label>
              <n-select
                v-model:value="editableMapping.customer_phone"
                size="small"
                clearable
                placeholder="— Optional —"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Customer Email</label>
              <n-select
                v-model:value="editableMapping.customer_email"
                size="small"
                clearable
                placeholder="— Optional —"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div class="map-field">
              <label>Sales Channel</label>
              <n-select
                v-model:value="editableMapping.channel"
                size="small"
                clearable
                placeholder="— Optional —"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>

            <div v-if="!authStore.isEmployee" class="map-field">
              <label>Unit Cost</label>
              <n-select
                v-model:value="editableMapping.unit_cost"
                size="small"
                clearable
                placeholder="Use catalog cost"
                :options="columnSelectOptions"
                @update:value="refreshPreview"
              />
            </div>
          </div>

          <!-- Verification Summary Strip -->
          <div class="verify-strip">
            <div class="verify-stat">
              <span>Orders to Import</span>
              <strong class="pi-tabular">{{ importPreview.summary.estimated_orders.toLocaleString('en-IN') }}</strong>
              <small>{{ importPreview.summary.valid_line_items.toLocaleString('en-IN') }} line items · {{ importPreview.summary.estimated_units.toLocaleString('en-IN') }} units</small>
            </div>
            <div class="verify-stat highlight">
              <span>Computed Total Revenue</span>
              <strong class="pi-mono">₹{{ Number(importPreview.summary.estimated_revenue || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</strong>
              <small v-if="importPreview.summary.date_range">{{ importPreview.summary.date_range.start }} → {{ importPreview.summary.date_range.end }}</small>
              <small v-else>Verify this matches your sheet total</small>
            </div>
            <div class="verify-stat">
              <span>New Catalog Products</span>
              <strong class="pi-tabular">{{ importPreview.summary.new_products_count }}</strong>
              <small>{{ importPreview.summary.new_products_count > 0 ? 'Auto-added with SKU codes' : 'All items match existing SKUs' }}</small>
            </div>
            <div class="verify-stat" :class="{ warn: importPreview.summary.quarantined_rows > 0 }">
              <span>Skipped / Bad Rows</span>
              <strong class="pi-tabular">{{ importPreview.summary.quarantined_rows }}</strong>
              <small>{{ importPreview.summary.quarantined_rows > 0 ? 'Quarantined safely below' : 'Zero errors detected' }}</small>
            </div>
          </div>

          <!-- Sample Cleaned Rows Table -->
          <div v-if="importPreview.sample_rows?.length" class="preview-table-wrap">
            <p class="preview-caption">First {{ importPreview.sample_rows.length }} cleaned line items (preview before saving)</p>
            <n-data-table
              :columns="previewColumns"
              :data="importPreview.sample_rows"
              :bordered="false"
              size="small"
            />
          </div>

          <!-- Quarantined Rows Details -->
          <div v-if="importPreview.quarantine_samples?.length" class="quarantine-box">
            <strong>Quarantined rows (skipped without blocking valid orders):</strong>
            <ul>
              <li v-for="q in importPreview.quarantine_samples" :key="q.row_number">
                <span class="pi-mono">Row {{ q.row_number }}:</span> {{ q.reason }}
                <em v-if="q.raw_preview"> — "{{ q.raw_preview }}"</em>
              </li>
            </ul>
          </div>

          <!-- Commit Footer -->
          <div class="smart-footer">
            <div class="smart-checks">
              <n-checkbox v-model:checked="autoCreateProducts">
                Auto-create {{ importPreview.summary.new_products_count || '' }} new catalog product(s)
              </n-checkbox>
              <n-checkbox v-model:checked="saveFormatProfile">
                Remember this spreadsheet format for 1-click future uploads
              </n-checkbox>
            </div>
            <div style="display: flex; gap: 10px">
              <n-button @click="resetImport">Cancel</n-button>
              <n-button
                type="primary"
                :loading="committingImport"
                :disabled="importPreview.summary.valid_line_items === 0 || previewLoading"
                @click="confirmSmartImport"
              >
                <template #icon><CheckCircle2 :size="15" /></template>
                Confirm &amp; Import {{ importPreview.summary.estimated_orders }} Order(s)
              </n-button>
            </div>
          </div>
        </div>
      </section>
    </Motion>

    <!-- Main Tabbed Surface -->
    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28 }"
    >
      <div class="pi-surface">
        <div class="tabs-bar">
          <button
            v-for="t in tabItems"
            :key="t.key"
            class="tab-btn"
            :class="{ active: activeTab === t.key }"
            @click="activeTab = t.key"
          >
            {{ t.label }}
          </button>
        </div>

        <!-- Recent Orders -->
        <div v-if="activeTab === 'orders'">
          <n-data-table
            :columns="orderColumns"
            :data="orders"
            :pagination="{ pageSize: 18 }"
            :bordered="false"
            :striped="true"
          />
        </div>

        <!-- Sales Analytics (ECharts) -->
        <div v-else-if="activeTab === 'analytics'" style="padding: 20px 24px">
          <div class="pi-section-head">
            <div>
              <h2 class="pi-section-title">Sales Over Time</h2>
              <p class="pi-section-sub">Aggregated order totals by period</p>
            </div>
            <div class="seg-group">
              <button
                v-for="g in ['daily', 'weekly', 'monthly']"
                :key="g"
                class="seg-btn"
                :class="{ active: granularity === g }"
                @click="changeGranularity(g)"
              >
                {{ g.charAt(0).toUpperCase() + g.slice(1) }}
              </button>
            </div>
          </div>
          <YuktiChart :option="salesChartOption" height="305px" />
        </div>

        <!-- By Product -->
        <div v-else-if="activeTab === 'products'">
          <n-data-table :columns="productColumns" :data="byProduct" :bordered="false" :striped="true" />
        </div>

        <!-- Customers -->
        <div v-else-if="activeTab === 'customers'">
          <n-data-table :columns="customerColumns" :data="customers" :bordered="false" :striped="true" />
        </div>

        <!-- Business Calendar -->
        <div v-else-if="activeTab === 'calendar'" style="padding: 20px 24px">
          <div style="margin-bottom: 16px">
            <h2 class="pi-section-title">Holidays, Festivals &amp; Store Closures</h2>
            <p class="pi-section-sub">
              Closed days are skipped during nightly accuracy checks; holidays and festivals help explain demand spikes.
            </p>
          </div>
          <div v-if="authStore.canManage" class="calendar-form">
            <span class="cal-date-lbl">Date <span class="pi-req" aria-hidden="true">*</span></span>
            <n-input v-model:value="calendarForm.date" placeholder="YYYY-MM-DD" style="width: 150px" />
            <n-checkbox v-model:checked="calendarForm.is_closed">Closed</n-checkbox>
            <n-checkbox v-model:checked="calendarForm.is_holiday">Holiday</n-checkbox>
            <n-checkbox v-model:checked="calendarForm.is_festival">Festival</n-checkbox>
            <n-input v-model:value="calendarForm.note" placeholder="Optional note (e.g. Diwali Sale)" style="flex: 1; min-width: 180px" />
            <n-button type="primary" @click="saveCalendar">Save Date</n-button>
          </div>
          <n-data-table :columns="calendarColumns" :data="calendarEntries" :bordered="false" :striped="true" size="small" />
        </div>
      </div>
    </Motion>

    <!-- New Order Modal -->
    <n-modal v-model:show="showOrderForm" preset="card" title="Record New Order" style="width: 680px; max-height: 90vh; overflow-y: auto">
      <n-form label-placement="top">
        <n-grid :cols="2" :x-gap="14">
          <n-form-item-gi label="Customer Name">
            <n-input v-model:value="orderForm.customer_name" placeholder="e.g. Rajesh Kumar (optional)" />
          </n-form-item-gi>
          <n-form-item-gi label="Customer Mobile Number">
            <n-input v-model:value="orderForm.customer_phone" placeholder="e.g. 98765 43210 (optional)" />
          </n-form-item-gi>
          <n-form-item-gi label="Customer Email (Optional)">
            <n-input v-model:value="orderForm.customer_email" placeholder="e.g. billing@client.com" />
          </n-form-item-gi>
          <n-form-item-gi label="Order Timestamp" show-require-mark>
            <n-date-picker v-model:value="orderForm.order_time" type="datetime" style="width: 100%" />
          </n-form-item-gi>
          <n-form-item-gi label="Sales Channel">
            <n-select v-model:value="orderForm.channel" :options="channelOptions" clearable placeholder="Optional" />
          </n-form-item-gi>
          <n-form-item-gi style="display: flex; align-items: center; padding-top: 22px">
            <n-checkbox v-model:checked="orderForm.is_promotion">Promotional discount applied</n-checkbox>
          </n-form-item-gi>
        </n-grid>

        <n-divider>Line Items</n-divider>

        <div class="line-item-head">
          <span style="flex: 2">Product <span class="pi-req" aria-hidden="true">*</span></span>
          <span style="width: 82px">Qty <span class="pi-req" aria-hidden="true">*</span></span>
          <span style="width: 110px">Unit Price (₹) <span class="pi-req" aria-hidden="true">*</span></span>
          <span v-if="!authStore.isEmployee" style="width: 110px">Unit Cost (₹)</span>
          <span style="width: 92px">Stock</span>
          <span style="width: 34px"></span>
        </div>

        <div v-for="(item, i) in orderForm.line_items" :key="i" class="line-item-row">
          <n-select
            v-model:value="item.product_id"
            :options="productOptions"
            placeholder="Select product"
            style="flex: 2"
            @update:value="(v) => autoFillPrice(v, i)"
          />
          <n-input-number v-model:value="item.quantity" :min="1" placeholder="Qty" style="width: 82px" />
          <n-input-number v-model:value="item.unit_price" :min="0" :step="0.01" placeholder="Price" style="width: 110px" />
          <n-input-number v-if="!authStore.isEmployee" v-model:value="item.unit_cost" :min="0" :step="0.01" placeholder="Cost" style="width: 110px" />
          <n-input-number v-model:value="item.inventory_level" :min="0" placeholder="Stock" style="width: 92px" />
          <n-button circle quaternary :disabled="orderForm.line_items.length === 1" @click="removeItem(i)">✕</n-button>
        </div>

        <n-button dashed block style="margin-top: 10px" @click="addItem">+ Add Line Item</n-button>

        <div class="order-totals pi-mono">
          <span>Subtotal: <strong>₹{{ orderTotal.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</strong></span>
          <span v-if="!authStore.isEmployee" style="margin-left: 20px">Est. Profit: <strong>₹{{ orderProfit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</strong></span>
        </div>

        <n-alert v-if="orderError" type="error" style="margin-top: 12px">{{ orderError }}</n-alert>
      </n-form>
      <template #footer>
        <div style="display: flex; justify-content: flex-end; gap: 10px">
          <n-button @click="showOrderForm = false">Cancel</n-button>
          <n-button type="primary" :loading="submitting" @click="submitOrder">Save Order</n-button>
        </div>
      </template>
    </n-modal>

    <!-- Order Detail Modal -->
    <n-modal v-model:show="showDetail" preset="card" :title="`Order ${selectedOrder?.order_id?.slice(0, 8) || ''}`" style="width: 540px">
      <div v-if="selectedOrder">
        <n-descriptions bordered :column="2" size="small">
          <n-descriptions-item label="Customer">{{ selectedOrder.customer_name || 'Walk-in' }}</n-descriptions-item>
          <n-descriptions-item label="Mobile">{{ selectedOrder.customer_phone || '—' }}</n-descriptions-item>
          <n-descriptions-item label="Email">{{ selectedOrder.customer_email || '—' }}</n-descriptions-item>
          <n-descriptions-item label="Channel">{{ selectedOrder.channel || '—' }}</n-descriptions-item>
          <n-descriptions-item label="Date">{{ new Date(selectedOrder.order_time).toLocaleString() }}</n-descriptions-item>
          <n-descriptions-item label="Revenue">₹{{ Number(selectedOrder.total_revenue || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</n-descriptions-item>
          <n-descriptions-item v-if="!authStore.isEmployee" label="Profit" :span="2">
            {{ selectedOrder.total_profit != null ? `₹${Number(selectedOrder.total_profit).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—' }}
          </n-descriptions-item>
        </n-descriptions>
        <n-divider>Items</n-divider>
        <n-data-table
          :columns="[
            { title: 'SKU', key: 'product_id', render: (r) => h('span', { class: 'pi-sku-pill' }, r.product_id) },
            { title: 'Qty', key: 'quantity' },
            { title: 'Unit Price', key: 'unit_price', render: (r) => h('span', { class: 'pi-mono' }, `₹${r.unit_price}`) },
            { title: 'Line Total', key: 'total', render: (r) => h('strong', { class: 'pi-mono' }, `₹${(r.quantity * r.unit_price).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
          ]"
          :data="selectedOrder.items"
          :bordered="false"
          size="small"
        />
      </div>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { ref, onMounted, computed, watch, h } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Plus,
  Sparkles,
  UploadCloud,
} from 'lucide-vue-next'
import {
  NAlert,
  NButton,
  NCheckbox,
  NDataTable,
  NDatePicker,
  NDescriptions,
  NDescriptionsItem,
  NDivider,
  NForm,
  NFormItemGi,
  NGrid,
  NInput,
  NInputNumber,
  NModal,
  NPopconfirm,
  NSelect,
  NSpin,
  NTag,
  NUpload,
  NUploadDragger,
} from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { useOrdersStore } from '@/stores/orders'
import { useProductsStore } from '@/stores/products'
import AppShell from '@/components/AppShell.vue'
import KpiStrip from '@/components/KpiStrip.vue'
import YuktiChart from '@/components/YuktiChart.vue'
import api from '@/services/api'

const authStore = useAuthStore()
const ordersStore = useOrdersStore()
const productsStore = useProductsStore()

const orders = ref([])
const byProduct = ref([])
const customers = ref([])
const aggregated = ref([])
const calendarEntries = ref([])
const summary = ref(null)
const products = ref([])
const activeTab = ref('orders')
const granularity = ref('daily')
const showOrderForm = ref(false)
const showImport = ref(false)
const showDetail = ref(false)
const selectedOrder = ref(null)
const submitting = ref(false)
const orderError = ref(null)

// Smart Importer state
const importFile = ref(null)
const importPreview = ref(null)
const previewLoading = ref(false)
const committingImport = ref(false)
const selectedSheet = ref(null)
const autoCreateProducts = ref(true)
const saveFormatProfile = ref(true)
const editableMapping = ref({
  product_id: null,
  product_name: null,
  quantity: null,
  price_value: null,
  price_mode: 'unit_price',
  order_time: null,
  date_dayfirst: true,
  invoice_id: null,
  customer_name: null,
  customer_phone: null,
  customer_email: null,
  unit_cost: null,
  channel: null,
  is_promotion: null,
  inventory_level: null,
})

const columnSelectOptions = computed(() =>
  (importPreview.value?.columns || []).map((c) => ({ label: c, value: c }))
)

const previewColumns = computed(() => {
  const cols = [
    { title: 'Row', key: 'row_number', width: 62, render: (r) => h('span', { class: 'pi-mono', style: 'color:var(--ink-3)' }, `#${r.row_number}`) },
    { title: 'Date', key: 'date', width: 105, render: (r) => h('span', { class: 'pi-mono' }, r.date) },
    {
      title: 'SKU',
      key: 'product_id',
      render: (r) => h('div', { style: 'display:flex;align-items:center;gap:6px' }, [
        h('span', { class: 'pi-sku-pill' }, r.product_id),
        r.is_new_product ? h(NTag, { type: 'success', size: 'tiny', round: true }, { default: () => 'NEW' }) : null,
      ]),
    },
    { title: 'Product', key: 'product_name' },
    { title: 'Qty', key: 'quantity', width: 68, render: (r) => h('span', { class: 'pi-tabular' }, r.quantity) },
    { title: 'Unit Price', key: 'unit_price', render: (r) => h('span', { class: 'pi-mono' }, `₹${Number(r.unit_price).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
    { title: 'Line Revenue', key: 'line_revenue', render: (r) => h('strong', { class: 'pi-mono' }, `₹${Number(r.line_revenue).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
    { title: 'Customer', key: 'customer' },
  ]
  return cols
})

function toggleSmartImport() {
  showImport.value = !showImport.value
}

function resetImport() {
  importFile.value = null
  importPreview.value = null
  selectedSheet.value = null
  previewLoading.value = false
}

async function handleSmartFileSelect(data) {
  const rawFile = data?.file?.file
  if (!rawFile) return
  importFile.value = rawFile
  previewLoading.value = true
  importPreview.value = null
  try {
    const res = await ordersStore.previewSmartImport(rawFile)
    importPreview.value = res
    selectedSheet.value = res.sheet_name || null
    editableMapping.value = { ...res.proposed_mapping }
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not inspect spreadsheet')
    resetImport()
  } finally {
    previewLoading.value = false
  }
}

async function refreshPreview() {
  if (!importFile.value) return
  previewLoading.value = true
  try {
    const sheetChanged = selectedSheet.value && selectedSheet.value !== importPreview.value?.sheet_name
    const res = await ordersStore.previewSmartImport(
      importFile.value,
      sheetChanged ? null : editableMapping.value,
      selectedSheet.value
    )
    importPreview.value = res
    if (sheetChanged) {
      editableMapping.value = { ...res.proposed_mapping }
    }
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Could not refresh preview')
  } finally {
    previewLoading.value = false
  }
}

function setPriceMode(mode) {
  if (editableMapping.value.price_mode === mode) return
  editableMapping.value.price_mode = mode
  refreshPreview()
}

function setDateMode(dayfirst) {
  if (editableMapping.value.date_dayfirst === dayfirst) return
  editableMapping.value.date_dayfirst = dayfirst
  refreshPreview()
}

async function confirmSmartImport() {
  if (!importFile.value || !importPreview.value) return
  committingImport.value = true
  try {
    const res = await ordersStore.commitSmartImport(importFile.value, editableMapping.value, {
      sheetName: selectedSheet.value,
      autoCreateProducts: autoCreateProducts.value,
      saveProfile: saveFormatProfile.value,
    })
    const createdNote = res.products_created > 0 ? ` · ${res.products_created} new SKU(s) added` : ''
    toast.success(
      `Imported ${res.orders_created} order(s) (₹${Number(res.imported_revenue || 0).toLocaleString('en-IN')})${createdNote}`
    )
    orders.value = await ordersStore.fetchOrders()
    summary.value = await ordersStore.fetchSummary()
    products.value = await productsStore.fetchProducts()
    resetImport()
    showImport.value = false
  } catch (err) {
    toast.error(err.response?.data?.detail || 'Smart import failed')
  } finally {
    committingImport.value = false
  }
}

const tabItems = [
  { key: 'orders', label: 'Recent Orders' },
  { key: 'analytics', label: 'Sales Over Time' },
  { key: 'products', label: 'By Product' },
  { key: 'customers', label: 'Customers' },
  { key: 'calendar', label: 'Business Calendar' },
]

const calendarForm = ref({
  date: new Date().toISOString().slice(0, 10),
  is_closed: false,
  is_holiday: false,
  is_festival: false,
  note: '',
})

const channelOptions = [
  { label: 'In-Store', value: 'in-store' },
  { label: 'Online', value: 'online' },
  { label: 'Phone', value: 'phone' },
  { label: 'Wholesale', value: 'wholesale' },
]

const kpiItems = computed(() => {
  const s = summary.value
  const totalOrders = s?.total_orders ?? 0
  const rev = s?.total_revenue ?? 0
  const items = [
    { label: 'Total Orders', value: totalOrders.toLocaleString('en-IN'), sub: `${s?.total_line_items ?? 0} line items` },
    { label: 'Total Revenue', value: `₹${Number(rev).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`, sub: totalOrders ? `Avg. ₹${(rev / totalOrders).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} / order` : 'No orders yet' },
  ]
  if (!authStore.isEmployee && s?.total_profit != null) {
    items.push({
      label: 'Total Profit',
      value: `₹${Number(s.total_profit).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`,
      tone: 'pos',
      sub: 'Net of unit cost',
    })
  } else {
    items.push({
      label: 'Date Span',
      value: s?.date_range ? `${s.date_range.start}` : '—',
      sub: s?.date_range ? `Through ${s.date_range.end}` : 'No range',
    })
  }
  items.push({
    label: 'Unique Customers',
    value: String(s?.unique_customers ?? 0),
    sub: 'Identified buyers',
  })
  return items
})

const salesChartOption = computed(() => {
  const showProfit = !authStore.isEmployee && aggregated.value.some((d) => d.profit != null)
  const series = [
    {
      name: 'Revenue (₹)',
      type: 'bar',
      barMaxWidth: 28,
      data: aggregated.value.map((d) => Number(d.revenue || 0)),
      itemStyle: { color: '#10b981', borderRadius: [5, 5, 0, 0] },
    },
  ]
  if (showProfit) {
    series.push({
      name: 'Net Profit (₹)',
      type: 'bar',
      barMaxWidth: 28,
      data: aggregated.value.map((d) => Number(d.profit || 0)),
      itemStyle: { color: '#6366f1', borderRadius: [5, 5, 0, 0] },
    })
  }
  return {
    legend: showProfit ? { show: true } : undefined,
    xAxis: {
      type: 'category',
      data: aggregated.value.map((d) => d.period),
    },
    yAxis: {
      type: 'value',
      axisLabel: { formatter: (v) => `₹${Number(v).toLocaleString('en-IN')}` },
    },
    series,
  }
})

const productOptions = computed(() =>
  products.value.map((p) => ({ label: `${p.product_name} (${p.product_id})`, value: p.product_id }))
)

const orderForm = ref({
  customer_name: '',
  customer_phone: '',
  customer_email: '',
  order_time: Date.now(),
  channel: null,
  is_promotion: false,
  line_items: [{ product_id: null, quantity: 1, unit_price: null, unit_cost: null, inventory_level: null }],
})

const orderTotal = computed(() =>
  orderForm.value.line_items.reduce((sum, i) => sum + (i.quantity || 0) * (i.unit_price || 0), 0)
)

const orderProfit = computed(() =>
  orderForm.value.line_items.reduce((sum, i) => {
    const p = products.value.find((pr) => pr.product_id === i.product_id)
    const cost = i.unit_cost ?? p?.cost ?? 0
    return sum + (i.quantity || 0) * ((i.unit_price || 0) - cost)
  }, 0)
)

const orderColumns = computed(() => {
  const cols = [
    { title: 'Timestamp', key: 'order_time', width: 170, render: (r) => h('span', { class: 'pi-mono', style: 'font-size:12px' }, new Date(r.order_time).toLocaleString()) },
    {
      title: 'Customer',
      key: 'customer_name',
      render: (r) => {
        const primary = r.customer_name || r.customer_phone || r.customer_email || 'Walk-in'
        const subParts = []
        if (r.customer_phone && r.customer_phone !== primary) subParts.push(r.customer_phone)
        if (r.customer_email && r.customer_email !== primary) subParts.push(r.customer_email)
        return h('div', { style: 'display:flex;flex-direction:column' }, [
          h('span', null, primary),
          subParts.length
            ? h('span', { class: 'pi-mono', style: 'font-size:11px;color:var(--ink-3)' }, subParts.join(' · '))
            : null,
        ])
      },
    },
    { title: 'Items', key: 'items', render: (r) => `${r.items?.length || 0} item(s)` },
    { title: 'Revenue', key: 'total_revenue', render: (r) => h('strong', { class: 'pi-mono' }, `₹${Number(r.total_revenue ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
  ]
  if (!authStore.isEmployee) {
    cols.push({
      title: 'Profit',
      key: 'total_profit',
      render: (r) => h('span', { class: 'pi-mono' }, r.total_profit != null ? `₹${Number(r.total_profit).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'),
    })
  }
  cols.push({ title: 'Channel', key: 'channel', render: (r) => r.channel || '—' })
  cols.push({
    title: '',
    key: 'actions',
    align: 'right',
    render: (r) => h('div', { style: 'display:flex;justify-content:flex-end;gap:6px' }, [
      h(NButton, { size: 'tiny', secondary: true, onClick: () => { selectedOrder.value = r; showDetail.value = true } }, { default: () => 'Details' }),
      authStore.canManage
        ? h(NPopconfirm, { onPositiveClick: () => deleteOrder(r.order_id) }, {
            default: () => 'Delete this order?',
            trigger: () => h(NButton, { size: 'tiny', quaternary: true, type: 'error' }, { default: () => 'Delete' }),
          })
        : null,
    ]),
  })
  return cols
})

const productColumns = computed(() => {
  const cols = [
    { title: 'SKU', key: 'product_id', render: (r) => h('span', { class: 'pi-sku-pill' }, r.product_id) },
    { title: 'Units Sold', key: 'total_quantity', render: (r) => h('span', { class: 'pi-tabular' }, r.total_quantity) },
    { title: 'Revenue', key: 'total_revenue', render: (r) => h('strong', { class: 'pi-mono' }, `₹${Number(r.total_revenue ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
  ]
  if (!authStore.isEmployee) {
    cols.push({
      title: 'Profit',
      key: 'total_profit',
      render: (r) => h('span', { class: 'pi-mono' }, r.total_profit != null ? `₹${Number(r.total_profit).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'),
    })
  }
  cols.push({ title: 'Avg. Price', key: 'avg_price', render: (r) => h('span', { class: 'pi-mono' }, `₹${Number(r.avg_price ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) })
  cols.push({ title: 'Orders', key: 'orders' })
  return cols
})

const customerColumns = [
  { title: 'Customer', key: 'customer_name', render: (r) => r.customer_name || '—' },
  {
    title: 'Mobile Number',
    key: 'customer_phone',
    render: (r) => h('span', { class: 'pi-mono' }, r.customer_phone || '—'),
  },
  {
    title: 'Email',
    key: 'customer_email',
    render: (r) => h('span', { class: 'pi-mono', style: 'font-size:12px;color:var(--ink-2)' }, r.customer_email || '—'),
  },
  { title: 'Orders', key: 'total_orders' },
  { title: 'Total Spent', key: 'total_spent', render: (r) => h('strong', { class: 'pi-mono' }, `₹${Number(r.total_spent ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) },
  { title: 'First Order', key: 'first_order', render: (r) => h('span', { class: 'pi-mono' }, r.first_order) },
  { title: 'Last Order', key: 'last_order', render: (r) => h('span', { class: 'pi-mono' }, r.last_order) },
]

const calendarColumns = computed(() => {
  const cols = [
    { title: 'Date', key: 'date', render: (r) => h('span', { class: 'pi-mono' }, r.date) },
    {
      title: 'Type',
      key: 'flags',
      render: (r) => h('div', { style: 'display:flex;gap:6px' }, [
        r.is_closed ? h(NTag, { type: 'error', size: 'small', round: true }, { default: () => 'Closed' }) : null,
        r.is_holiday ? h(NTag, { type: 'warning', size: 'small', round: true }, { default: () => 'Holiday' }) : null,
        r.is_festival ? h(NTag, { type: 'info', size: 'small', round: true }, { default: () => 'Festival' }) : null,
      ]),
    },
    { title: 'Note', key: 'note', render: (r) => r.note || '—' },
  ]
  if (authStore.canManage) {
    cols.push({
      title: '',
      key: 'del',
      align: 'right',
      render: (r) => h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => deleteCalendar(r.id) }, { default: () => 'Remove' }),
    })
  }
  return cols
})

function addItem() {
  orderForm.value.line_items.push({ product_id: null, quantity: 1, unit_price: null, unit_cost: null, inventory_level: null })
}

function removeItem(i) {
  orderForm.value.line_items.splice(i, 1)
}

function autoFillPrice(productId, index) {
  const product = products.value.find((p) => p.product_id === productId)
  if (product) {
    orderForm.value.line_items[index].unit_price = product.base_price
    orderForm.value.line_items[index].unit_cost = product.cost
  }
}

async function submitOrder() {
  orderError.value = null
  const validItems = orderForm.value.line_items.filter((i) => i.product_id && i.unit_price != null)
  if (!validItems.length) {
    orderError.value = 'Add at least one item with product and price'
    return
  }
  submitting.value = true
  try {
    await ordersStore.createOrder({
      customer_name: orderForm.value.customer_name?.trim() || null,
      customer_phone: orderForm.value.customer_phone?.trim() || null,
      customer_email: orderForm.value.customer_email?.trim() || null,
      order_time: new Date(orderForm.value.order_time).toISOString(),
      channel: orderForm.value.channel,
      is_promotion: orderForm.value.is_promotion,
      line_items: validItems,
    })
    toast.success('Order recorded')
    orders.value = await ordersStore.fetchOrders()
    summary.value = await ordersStore.fetchSummary()
    showOrderForm.value = false
    orderForm.value = {
      customer_name: '',
      customer_phone: '',
      customer_email: '',
      order_time: Date.now(),
      channel: null,
      is_promotion: false,
      line_items: [{ product_id: null, quantity: 1, unit_price: null, unit_cost: null, inventory_level: null }],
    }
  } catch (err) {
    const detail = err.response?.data?.detail
    orderError.value = Array.isArray(detail) && detail.length
      ? (detail[0]?.msg?.replace(/^Value error,\s*/i, '') || 'Invalid order details')
      : (detail || 'Failed to create order')
  } finally {
    submitting.value = false
  }
}

async function deleteOrder(orderId) {
  await ordersStore.deleteOrder(orderId)
  orders.value = orders.value.filter((o) => o.order_id !== orderId)
  summary.value = await ordersStore.fetchSummary()
  toast.success('Order deleted')
}

async function changeGranularity(g) {
  granularity.value = g
  await fetchAggregated()
}

async function fetchAggregated() {
  const res = await api.get(`/orders/aggregated?granularity=${granularity.value}`)
  aggregated.value = res.data || []
}

async function fetchCalendar() {
  const res = await api.get('/orders/calendar')
  calendarEntries.value = res.data
}

async function saveCalendar() {
  await api.post('/orders/calendar', calendarForm.value)
  calendarForm.value.note = ''
  toast.success('Business calendar date saved')
  await fetchCalendar()
}

async function deleteCalendar(id) {
  await api.delete(`/orders/calendar/${id}`)
  toast.success('Calendar entry removed')
  await fetchCalendar()
}

watch(activeTab, async (tab) => {
  if (tab === 'analytics') await fetchAggregated()
  if (tab === 'products') {
    const res = await api.get('/orders/by-product')
    byProduct.value = res.data
  }
  if (tab === 'customers') {
    const res = await api.get('/orders/customers')
    customers.value = res.data
  }
  if (tab === 'calendar') await fetchCalendar()
})

onMounted(async () => {
  orders.value = await ordersStore.fetchOrders()
  summary.value = await ordersStore.fetchSummary()
  products.value = await productsStore.fetchProducts()
})
</script>

<style scoped>
.smart-import-card {
  margin-bottom: 20px;
  border-color: var(--brand-border);
  background:
    radial-gradient(ellipse 460px 180px at 10% 0%, var(--brand-soft), transparent 72%),
    var(--surface);
}

.smart-eyebrow {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--brand);
  margin-bottom: 3px;
}

.yukti-dragger {
  border-radius: 12px !important;
  background: var(--bg-subtle) !important;
  border: 1.5px dashed var(--hairline-strong) !important;
  padding: 26px 18px !important;
}

.dragger-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  text-align: center;
}

.dragger-icon {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  margin-bottom: 4px;
}

.dragger-inner strong {
  font-size: 14px;
  color: var(--ink);
}

.dragger-inner span {
  font-size: 12px;
  color: var(--ink-3);
  max-width: 560px;
}

.smart-loading {
  padding: 26px 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  font-size: 13px;
  color: var(--ink-2);
}

.smart-review {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.detect-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.detect-chip {
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--hairline);
  background: var(--bg-subtle);
  color: var(--ink-2);
}

.detect-chip em {
  font-style: normal;
  color: var(--ink-3);
  font-size: 10.5px;
}

.detect-chip.saved {
  background: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--brand);
}

.detect-chip.auto {
  border-color: var(--brand-border);
  color: var(--ink);
}

.sheet-picker {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-3);
}

.ambiguity-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ambiguity-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 9px;
  background: var(--warn-soft);
  border: 1px solid var(--warn-border);
  color: var(--ink);
  font-size: 12px;
}

.amb-ico {
  color: var(--warn);
  flex-shrink: 0;
}

.mapping-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(215px, 1fr));
  gap: 12px;
  padding: 14px;
  border-radius: 11px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
}

.map-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.map-field label {
  font-size: 11.5px;
  font-weight: 650;
  color: var(--ink-2);
}

.req-star {
  color: var(--brand);
}

.req-hint {
  font-weight: 500;
  color: var(--ink-3);
}

.map-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.mini-toggle {
  display: inline-flex;
  border-radius: 6px;
  border: 1px solid var(--hairline-strong);
  background: var(--surface);
  overflow: hidden;
}

.mini-toggle button {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: 10px;
  font-weight: 650;
  padding: 2px 6px;
  cursor: pointer;
}

.mini-toggle button.active {
  background: var(--brand-solid);
  color: #ffffff;
}

.verify-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
}

.verify-stat {
  padding: 11px 14px;
  border-radius: 10px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.verify-stat.highlight {
  background: var(--brand-soft);
  border-color: var(--brand-border);
}

.verify-stat.warn {
  border-color: var(--warn-border);
}

.verify-stat span {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-3);
}

.verify-stat strong {
  font-size: 19px;
  font-weight: 750;
  color: var(--ink);
}

.verify-stat small {
  font-size: 11px;
  color: var(--ink-3);
}

.preview-table-wrap {
  border: 1px solid var(--hairline);
  border-radius: 10px;
  overflow: hidden;
}

.preview-caption {
  padding: 8px 12px;
  font-size: 11.5px;
  font-weight: 650;
  color: var(--ink-2);
  background: var(--bg-subtle);
  border-bottom: 1px solid var(--hairline);
}

.quarantine-box {
  padding: 10px 14px;
  border-radius: 9px;
  background: var(--bg-subtle);
  border: 1px solid var(--warn-border);
  font-size: 12px;
  color: var(--ink-2);
}

.quarantine-box ul {
  margin: 6px 0 0 16px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.quarantine-box em {
  color: var(--ink-3);
  font-style: normal;
}

.smart-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding-top: 6px;
  border-top: 1px solid var(--hairline);
}

.smart-checks {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
}

.tabs-bar {
  display: flex;
  gap: 4px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--hairline);
  overflow-x: auto;
}

.tab-btn {
  height: 32px;
  padding: 0 13px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 550;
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

.line-item-head {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-2);
}

.line-item-row {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}

.cal-date-lbl {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-2);
}

.order-totals {
  margin-top: 16px;
  text-align: right;
  font-size: 13.5px;
  color: var(--ink-2);
}

.order-totals strong {
  color: var(--ink);
  font-size: 15px;
}

.calendar-form {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

@media (max-width: 900px) {
  .verify-strip {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
