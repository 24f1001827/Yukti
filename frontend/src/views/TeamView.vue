<template>
  <AppShell
    section="Team Access"
    title="Team &amp; Permissions"
    subtitle="Invite staff to manage stock and orders while keeping unit costs, profit margins, and price changes owner-only."
  >
    <template #actions>
      <n-button secondary :loading="loading" @click="fetchEmployees">
        <template #icon><RefreshCw :size="14" /></template>
        Refresh
      </n-button>
      <n-button type="primary" @click="openModal">
        <template #icon><UserPlus :size="15" /></template>
        Add Staff Member
      </n-button>
    </template>

    <Motion
      :initial="{ opacity: 0, y: 10 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28 }"
    >
      <div class="team-stage">
        <!-- Left: Staff Directory -->
        <section class="pi-surface">
          <div class="table-head">
            <h2 class="pi-section-title">Workspace Staff ({{ employees.length }})</h2>
            <p class="pi-section-sub">Accounts sharing access to your catalog, orders, and inventory</p>
          </div>

          <n-spin :show="loading">
            <div v-if="!employees.length" class="empty-team">
              <div class="empty-ico"><ShieldCheck :size="22" /></div>
              <p class="empty-title">No staff members added yet</p>
              <p class="empty-sub">Create a staff login for warehouse or store employees who handle restocking and order entry.</p>
              <n-button size="small" type="primary" style="margin-top: 12px" @click="openModal">
                + Add Staff Member
              </n-button>
            </div>
            <table v-else class="clean-table">
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Email</th>
                  <th>Access Level</th>
                  <th style="text-align: right">Action</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="emp in employees" :key="emp.id">
                  <td>
                    <div class="member-cell">
                      <span class="member-avatar">{{ emp.name?.[0]?.toUpperCase() || 'S' }}</span>
                      <strong>{{ emp.name }}</strong>
                    </div>
                  </td>
                  <td>{{ emp.email }}</td>
                  <td><span class="role-badge">Staff · Operations</span></td>
                  <td style="text-align: right">
                    <div style="display: flex; justify-content: flex-end; gap: 6px">
                      <n-button size="tiny" secondary @click="openResetModal(emp)">Reset Password</n-button>
                      <n-button size="tiny" type="error" quaternary @click="removeEmployee(emp)">Remove</n-button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </n-spin>
        </section>

        <!-- Right: Role Capabilities Reference -->
        <aside class="pi-surface-pad">
          <div class="aside-head">
            <ShieldCheck :size="18" style="color: var(--brand)" />
            <h2 class="pi-section-title">Role-Based Protection</h2>
          </div>
          <p class="pi-section-sub" style="margin-bottom: 16px">Enforced automatically across UI, PDF exports, and Yukti AI</p>

          <div class="perm-list">
            <div class="perm-item allowed">
              <span class="perm-mark"><Check :size="12" /></span>
              <div>
                <strong>Inventory &amp; Restocking</strong>
                <span>View stock alerts and log incoming shipments</span>
              </div>
            </div>
            <div class="perm-item allowed">
              <span class="perm-mark"><Check :size="12" /></span>
              <div>
                <strong>Order Entry &amp; CSV Import</strong>
                <span>Record sales and view gross revenue summaries</span>
              </div>
            </div>
            <div class="perm-item allowed">
              <span class="perm-mark"><Check :size="12" /></span>
              <div>
                <strong>Scoped Yukti AI Advisor</strong>
                <span>Ask questions about demand, revenue, and stock</span>
              </div>
            </div>
            <div class="perm-item blocked">
              <span class="perm-mark"><Lock :size="11" /></span>
              <div>
                <strong>Unit Costs &amp; Profit Redacted</strong>
                <span>Margins and profit totals are hidden everywhere</span>
              </div>
            </div>
            <div class="perm-item blocked">
              <span class="perm-mark"><Lock :size="11" /></span>
              <div>
                <strong>No Price or Experiment Mutations</strong>
                <span>Cannot apply prices, launch A/B tests, or edit catalog</span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </Motion>

    <n-modal v-model:show="showModal" preset="card" title="Add Staff Member" style="width: 440px">
      <div class="modal-form">
        <label>Full Name <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="form.name" placeholder="e.g. Priya Sharma" />
        <label>Work Email <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="form.email" placeholder="priya@company.com" />
        <label>Temporary Password (min. 8 characters) <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="form.password" type="password" show-password-on="click" placeholder="••••••••" />
        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 12px">
          <n-button @click="showModal = false">Cancel</n-button>
          <n-button type="primary" :loading="saving" @click="addEmployee">Create Account</n-button>
        </div>
      </div>
    </n-modal>

    <n-modal v-model:show="showResetModal" preset="card" :title="`Reset Password · ${resetTarget?.name || ''}`" style="width: 420px">
      <div class="modal-form">
        <p style="margin: 0 0 4px; font-size: 12.5px; color: var(--ink-3)">
          Set a new password for <strong style="color: var(--ink)">{{ resetTarget?.email }}</strong>.
        </p>
        <label>New Password (min. 8 characters) <span class="pi-req" aria-hidden="true">*</span></label>
        <n-input v-model:value="resetPasswordValue" type="password" show-password-on="click" placeholder="••••••••" />
        <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 12px">
          <n-button @click="showResetModal = false">Cancel</n-button>
          <n-button type="primary" :loading="resettingPw" @click="submitStaffReset">Update Password</n-button>
        </div>
      </div>
    </n-modal>
  </AppShell>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { Motion } from 'motion-v'
import { toast } from 'vue-sonner'
import { Check, Lock, RefreshCw, ShieldCheck, UserPlus } from 'lucide-vue-next'
import { NButton, NInput, NModal, NSpin } from 'naive-ui'
import AppShell from '@/components/AppShell.vue'
import api from '@/services/api'

const employees = ref([])
const loading = ref(false)
const saving = ref(false)
const showModal = ref(false)
const form = ref({ name: '', email: '', password: '' })

const showResetModal = ref(false)
const resetTarget = ref(null)
const resetPasswordValue = ref('')
const resettingPw = ref(false)

async function fetchEmployees() {
  loading.value = true
  try {
    const res = await api.get('/team/employees')
    employees.value = res.data?.employees || []
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to load team members')
  } finally {
    loading.value = false
  }
}

function openModal() {
  form.value = { name: '', email: '', password: '' }
  showModal.value = true
}

async function addEmployee() {
  saving.value = true
  try {
    await api.post('/team/employees', form.value)
    showModal.value = false
    toast.success(`Created staff account for ${form.value.email}`)
    await fetchEmployees()
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to add staff member')
  } finally {
    saving.value = false
  }
}

async function removeEmployee(emp) {
  try {
    await api.delete(`/team/employees/${emp.id}`)
    toast.success(`Removed ${emp.email} from your workspace`)
    await fetchEmployees()
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to remove staff member')
  }
}

function openResetModal(emp) {
  resetTarget.value = emp
  resetPasswordValue.value = ''
  showResetModal.value = true
}

async function submitStaffReset() {
  if (!resetTarget.value) return
  if (resetPasswordValue.value.length < 8) {
    toast.error('Password must be at least 8 characters')
    return
  }
  resettingPw.value = true
  try {
    await api.put(`/team/employees/${resetTarget.value.id}/password`, {
      new_password: resetPasswordValue.value,
    })
    toast.success(`Updated password for ${resetTarget.value.email}`)
    showResetModal.value = false
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'Failed to update staff password')
  } finally {
    resettingPw.value = false
  }
}

onMounted(fetchEmployees)
</script>

<style scoped>
.team-stage {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(300px, 0.85fr);
  gap: 20px;
  align-items: start;
}

.table-head {
  padding: 18px 20px 14px;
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
  padding: 12px 20px;
  border-bottom: 1px solid var(--hairline);
}

.clean-table tr:last-child td {
  border-bottom: 0;
}

.member-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.member-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  font-size: 11.5px;
  font-weight: 700;
  display: grid;
  place-items: center;
}

.role-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-2);
}

.empty-team {
  padding: 48px 24px;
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

.empty-title {
  font-weight: 650;
  color: var(--ink);
}

.empty-sub {
  font-size: 12.5px;
  color: var(--ink-3);
  max-width: 380px;
  margin: 4px auto 0;
}

.aside-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.perm-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.perm-item {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  font-size: 12.5px;
}

.perm-mark {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  margin-top: 1px;
}

.perm-item.allowed .perm-mark {
  background: var(--pos-soft);
  border: 1px solid var(--brand-border);
  color: var(--pos);
}

.perm-item.blocked .perm-mark {
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink-3);
}

.perm-item strong {
  display: block;
  color: var(--ink);
  font-weight: 600;
}

.perm-item span {
  color: var(--ink-3);
  font-size: 12px;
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

@media (max-width: 960px) {
  .team-stage {
    grid-template-columns: 1fr;
  }
}
</style>
