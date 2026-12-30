<template>
  <div class="landing pi-backdrop">
    <header class="pub-header">
      <nav class="pub-nav">
        <button class="brand-btn" aria-label="Yukti home" @click="router.push('/')">
          <YuktiLogo />
        </button>

        <div class="pub-links">
          <a href="#simulator">Live Preview</a>
          <a href="#capabilities">Capabilities</a>
          <a href="#workflow">Workflow</a>
        </div>

        <div class="pub-actions">
          <button
            class="theme-btn"
            :title="uiStore.isDark ? 'Switch to Daylight' : 'Switch to Midnight Dark'"
            aria-label="Toggle theme"
            @click="uiStore.toggleTheme()"
          >
            <Sun v-if="uiStore.isDark" :size="15" />
            <Moon v-else :size="15" />
          </button>
          <button class="btn-text" @click="router.push({ name: 'login' })">Sign in</button>
          <button class="btn-solid" @click="router.push({ name: 'login' })">
            <span>Open Workspace</span>
            <ArrowRight :size="15" />
          </button>
        </div>
      </nav>
    </header>

    <main class="pub-container">
      <!-- Animated Hero -->
      <Motion
        as="section"
        class="hero"
        :initial="{ opacity: 0, y: 18 }"
        :animate="{ opacity: 1, y: 0 }"
        :transition="{ duration: 0.45, ease: 'easeOut' }"
      >
        <div class="eyebrow-pill">
          <Sparkles :size="13" style="color: var(--brand)" />
          <span>Yukti · Pricing, Inventory &amp; Demand Intelligence</span>
        </div>

        <h1 class="hero-title">
          Price every product at its <span class="hero-grad">exact sweet spot.</span>
        </h1>

        <p class="hero-lead">
          Yukti turns historical sales into interactive price curves, early stockout alerts,
          live Option A/B experiments, and an AI business copilot—built for modern commerce teams.
        </p>

        <div class="hero-ctas">
          <button class="btn-solid btn-lg" @click="router.push({ name: 'login' })">
            <span>Launch Workspace</span>
            <ArrowRight :size="16" />
          </button>
          <button class="btn-subtle btn-lg" @click="router.push({ name: 'register' })">
            Create Owner Account
          </button>
        </div>
      </Motion>

      <!-- Interactive Live Simulator Frame -->
      <Motion
        id="simulator"
        as="section"
        class="app-frame"
        :initial="{ opacity: 0, y: 26 }"
        :animate="{ opacity: 1, y: 0 }"
        :transition="{ duration: 0.55, delay: 0.12, ease: 'easeOut' }"
      >
        <aside class="frame-rail">
          <div class="frame-brand">
            <YuktiLogo size="sm" subtitle="Owner Workspace" />
          </div>
          <div class="frame-cmd">
            <Search :size="12" />
            <span>Jump or search…</span>
            <kbd class="pi-mono">⌘K</kbd>
          </div>
          <div class="frame-group">
            <span class="fg-lbl">Intelligence</span>
            <div class="fg-item">Overview</div>
            <div class="fg-item active">Price Simulator</div>
            <div class="fg-item">Price Experiments</div>
            <div class="fg-item">Executive Reports</div>
          </div>
          <div class="frame-group">
            <span class="fg-lbl">Operations</span>
            <div class="fg-item">Catalog</div>
            <div class="fg-item">Sales &amp; Orders</div>
            <div class="fg-item">Inventory Health</div>
          </div>
        </aside>

        <div class="frame-stage">
          <div class="frame-topbar">
            <span class="frame-crumb">Yukti / <strong>Interactive Price Simulator</strong></span>
            <span class="interactive-badge">Try dragging the slider below</span>
          </div>

          <div class="frame-body">
            <!-- Live Reactive KPI Strip -->
            <div class="frame-kpis">
              <div class="fk-cell">
                <span>Simulated Price</span>
                <strong class="pi-mono">₹{{ demoPrice.toLocaleString('en-IN') }}</strong>
                <em :class="Math.abs(demoPrice - 860) <= 30 ? 'pos' : ''">
                  {{ Math.abs(demoPrice - 860) <= 30 ? '★ Optimal sweet spot' : 'Peak at ₹860' }}
                </em>
              </div>
              <div class="fk-cell">
                <span>Est. Daily Volume</span>
                <strong class="pi-mono">{{ demoUnits }} units</strong>
                <em>Price-sensitive demand</em>
              </div>
              <div class="fk-cell">
                <span>Projected Monthly Rev.</span>
                <strong class="pi-mono">₹{{ demoMonthlyRev.toLocaleString('en-IN') }}</strong>
                <em :class="demoLift >= 0 ? 'pos' : 'warn'">
                  {{ demoLift >= 0 ? '+' : '' }}{{ demoLift }}% vs ₹725 baseline
                </em>
              </div>
              <div class="fk-cell">
                <span>Gross Margin</span>
                <strong class="pi-mono">{{ demoMargin }}%</strong>
                <em class="pos">Unit cost ₹400</em>
              </div>
            </div>

            <!-- Interactive Slider Bar -->
            <div class="sim-bar">
              <div class="sim-bar-top">
                <div>
                  <strong>Espresso Beans (1kg)</strong>
                  <span class="pi-sku-pill" style="margin-left: 8px">SKU-104</span>
                </div>
                <span class="pi-mono sim-limits">Safe Limits: ₹650 – ₹1,050</span>
              </div>
              <input
                v-model.number="demoPrice"
                type="range"
                min="650"
                max="1050"
                step="10"
                class="sim-slider"
                aria-label="Simulate product price"
              />
              <div class="sim-ticks pi-mono">
                <span>₹650</span><span>₹750</span><span class="peak">₹860 (Optimal)</span><span>₹950</span><span>₹1,050</span>
              </div>
            </div>

            <div class="frame-split">
              <div class="frame-card">
                <div class="fc-head">
                  <div>
                    <strong>Revenue Curve</strong>
                    <span>Live projection across your price floor &amp; ceiling</span>
                  </div>
                </div>
                <svg viewBox="0 0 400 124" class="fc-svg" aria-hidden="true">
                  <defs>
                    <linearGradient id="yuktiHeroGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stop-color="#10b981" stop-opacity="0.28" />
                      <stop offset="100%" stop-color="#10b981" stop-opacity="0.0" />
                    </linearGradient>
                  </defs>
                  <line x1="16" y1="28" x2="384" y2="28" stroke="currentColor" stroke-opacity="0.07" />
                  <line x1="16" y1="68" x2="384" y2="68" stroke="currentColor" stroke-opacity="0.07" />
                  <line x1="16" y1="108" x2="384" y2="108" stroke="currentColor" stroke-opacity="0.09" />
                  <path
                    d="M 16 96 C 88 78, 150 22, 212 18 C 278 14, 332 60, 384 90 L 384 114 L 16 114 Z"
                    fill="url(#yuktiHeroGrad)"
                  />
                  <path
                    d="M 16 96 C 88 78, 150 22, 212 18 C 278 14, 332 60, 384 90"
                    fill="none"
                    stroke="#10b981"
                    stroke-width="2.5"
                    stroke-linecap="round"
                  />
                  <line :x1="markerX" y1="14" :x2="markerX" y2="114" stroke="#10b981" stroke-dasharray="3 3" stroke-opacity="0.6" />
                  <circle :cx="markerX" :cy="markerY" r="5.5" fill="#10b981" stroke="#090b10" stroke-width="2" />
                </svg>
              </div>

              <div class="frame-card">
                <div class="fc-head">
                  <div>
                    <strong>Yukti AI Advisor</strong>
                    <span>Accessible from any page via ⌘J</span>
                  </div>
                </div>
                <div class="fc-chat">
                  <div class="fc-msg user">Why did revenue jump last month?</div>
                  <div class="fc-msg bot">
                    Revenue rose <strong>+14.2%</strong> (+₹1,52,000), driven by higher volume on
                    <strong>Espresso Beans</strong> and your Option B price experiment.
                  </div>
                  <div class="fc-approve">
                    <span>Apply ₹{{ demoPrice.toLocaleString('en-IN') }} to Espresso Beans?</span>
                    <span class="fc-approve-btn" @click="router.push({ name: 'login' })">Approve →</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </Motion>

      <!-- Capabilities Bento -->
      <section id="capabilities" class="bento-section">
        <div class="section-intro">
          <span class="kicker">Platform Capabilities</span>
          <h2>Every lever of margin &amp; inventory, connected.</h2>
        </div>

        <div class="bento-grid">
          <Motion
            v-for="(feature, idx) in features"
            :key="feature.title"
            as="article"
            class="bento-cell"
            :initial="{ opacity: 0, y: 14 }"
            :while-in-view="{ opacity: 1, y: 0 }"
            :viewport="{ once: true }"
            :transition="{ duration: 0.3, delay: idx * 0.05 }"
          >
            <div class="bento-icon">
              <component :is="feature.icon" :size="18" />
            </div>
            <h3>{{ feature.title }}</h3>
            <p>{{ feature.description }}</p>
          </Motion>
        </div>
      </section>

      <!-- 3-Step Workflow -->
      <section id="workflow" class="steps-panel pi-surface">
        <div class="steps-intro">
          <span class="kicker">How Yukti Works</span>
          <h2>From order CSV to approved prices in minutes.</h2>
          <p>
            Invite warehouse or store staff with dedicated logins—they handle restocking and order entry while unit costs, margins, and price approvals stay owner-only.
          </p>
        </div>

        <ol class="steps-list">
          <li v-for="(step, idx) in steps" :key="step.title">
            <span class="step-idx pi-mono">0{{ idx + 1 }}</span>
            <div>
              <strong>{{ step.title }}</strong>
              <p>{{ step.detail }}</p>
            </div>
          </li>
        </ol>
      </section>
    </main>

    <footer class="pub-footer">
      <div class="pub-footer-inner">
        <YuktiLogo size="sm" />
        <span class="footer-copy">Yukti — Smart Pricing, Inventory &amp; Demand Intelligence</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Motion } from 'motion-v'
import {
  ArrowRight,
  Boxes,
  FileSpreadsheet,
  FlaskConical,
  Moon,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  TrendingUp,
} from 'lucide-vue-next'
import YuktiLogo from '@/components/YuktiLogo.vue'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const uiStore = useUiStore()

const demoPrice = ref(860)

const demoUnits = computed(() => {
  const diff = (demoPrice.value - 650) / 25
  return Math.max(18, Math.round(68 - diff * 2.35))
})

const demoMonthlyRev = computed(() => Math.round(demoPrice.value * demoUnits.value * 30))

const baselineRev = Math.round(725 * Math.round(68 - ((725 - 650) / 25) * 2.35) * 30)
const demoLift = computed(() => (((demoMonthlyRev.value - baselineRev) / baselineRev) * 100).toFixed(1))
const demoMargin = computed(() => Math.round(((demoPrice.value - 400) / demoPrice.value) * 100))

const markerX = computed(() => {
  const ratio = (demoPrice.value - 650) / (1050 - 650)
  return Math.round(16 + ratio * (384 - 16))
})

const markerY = computed(() => {
  const norm = (demoPrice.value - 860) / 212.5
  return Math.round(18 + norm * norm * 74)
})

const features = [
  {
    icon: TrendingUp,
    title: 'Interactive Price Simulator',
    description: 'Drag any SKU’s price across your safe floor and ceiling to inspect projected units, revenue, and margin live.',
  },
  {
    icon: Boxes,
    title: 'Stock-Aware Pricing',
    description: 'Monitors days of stock remaining with visual gauges, flags low items early, and protects margin when stock tightens.',
  },
  {
    icon: FlaskConical,
    title: 'Option A / B Experiments',
    description: 'Test challenger prices on live orders and track revenue lift with plain-English confidence indicators.',
  },
  {
    icon: Sparkles,
    title: 'Global AI Copilot (⌘J)',
    description: 'Slide open Yukti AI Advisor on any screen to decompose revenue shifts, spot anomalies, and approve price updates.',
  },
  {
    icon: FileSpreadsheet,
    title: 'Executive Briefings & PDFs',
    description: 'Automate daily, weekly, or monthly email digests with trend bars and one-click PDF exports.',
  },
  {
    icon: ShieldCheck,
    title: 'Role-Scoped Team Access',
    description: 'Empower staff to log orders and restock inventory while automatically redacting costs and profit margins.',
  },
]

const steps = [
  {
    title: 'Import your catalog & order history',
    detail: 'Upload a CSV or log purchases directly alongside your minimum and maximum price limits.',
  },
  {
    title: 'Simulate & compare price points',
    detail: 'Use interactive ECharts curves and live sliders to find the highest-earning price per SKU.',
  },
  {
    title: 'Approve prices & verify lift',
    detail: 'Apply new prices in one click or validate them first with a live Option A vs. Option B experiment.',
  },
]
</script>

<style scoped>
.landing {
  min-height: 100vh;
  color: var(--ink);
}

.pub-header {
  position: sticky;
  top: 0;
  z-index: 50;
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--hairline);
}

.pub-nav {
  max-width: 1220px;
  margin: 0 auto;
  height: 62px;
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.brand-btn {
  border: 0;
  background: transparent;
  padding: 0;
  cursor: pointer;
}

.pub-links {
  display: flex;
  gap: 28px;
}

.pub-links a {
  font-size: 13px;
  font-weight: 500;
  color: var(--ink-2);
  transition: color 0.14s;
}

.pub-links a:hover {
  color: var(--ink);
}

.pub-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.theme-btn {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink-2);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.theme-btn:hover {
  border-color: var(--hairline-strong);
  color: var(--ink);
}

.btn-text {
  border: 0;
  background: transparent;
  color: var(--ink-2);
  font-size: 13px;
  font-weight: 550;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.btn-text:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.btn-solid {
  border: 1px solid var(--brand);
  background: var(--brand-solid);
  color: #ffffff;
  font-size: 13px;
  font-weight: 600;
  padding: 8px 15px;
  border-radius: var(--radius-sm);
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
  box-shadow: 0 4px 18px rgba(16, 185, 129, 0.25);
  transition: all 0.15s ease;
}

.btn-solid:hover {
  background: var(--brand);
  transform: translateY(-1px);
}

.btn-subtle {
  border: 1px solid var(--hairline-strong);
  background: var(--surface);
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
  padding: 8px 15px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}

.btn-subtle:hover {
  background: var(--bg-subtle);
}

.btn-lg {
  height: 44px;
  padding: 0 20px;
  font-size: 14px;
}

.pub-container {
  max-width: 1220px;
  margin: 0 auto;
  padding: 0 24px 92px;
}

.hero {
  max-width: 820px;
  margin: 0 auto;
  padding: 76px 0 48px;
  text-align: center;
}

.eyebrow-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  box-shadow: var(--shadow-xs);
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-2);
  margin-bottom: 24px;
}

.hero-title {
  font-size: clamp(38px, 5.6vw, 62px);
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.042em;
}

.hero-grad {
  background: linear-gradient(135deg, #34d399 0%, #10b981 55%, #60a5fa 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.hero-lead {
  max-width: 620px;
  margin: 20px auto 0;
  font-size: 16.5px;
  line-height: 1.65;
  color: var(--ink-2);
}

.hero-ctas {
  margin-top: 30px;
  display: flex;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
}

/* Interactive Frame */
.app-frame {
  background: var(--surface);
  border: 1px solid var(--hairline-strong);
  border-radius: 20px;
  box-shadow: var(--shadow-lg);
  display: grid;
  grid-template-columns: 214px 1fr;
  overflow: hidden;
  margin-bottom: 92px;
}

.frame-rail {
  background: var(--bg-subtle);
  border-right: 1px solid var(--hairline);
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.frame-brand {
  padding: 0 4px 8px;
  border-bottom: 1px solid var(--hairline);
}

.frame-cmd {
  height: 30px;
  padding: 0 9px;
  border-radius: 7px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  color: var(--ink-3);
  font-size: 11px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.frame-cmd kbd {
  margin-left: auto;
  font-size: 9.5px;
}

.frame-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.fg-lbl {
  font-size: 10px;
  font-weight: 650;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ink-4);
  padding: 0 8px 4px;
}

.fg-item {
  font-size: 12px;
  color: var(--ink-2);
  padding: 7px 9px;
  border-radius: 7px;
}

.fg-item.active {
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--ink);
  font-weight: 600;
}

.frame-stage {
  background: var(--bg-canvas);
  display: flex;
  flex-direction: column;
}

.frame-topbar {
  height: 46px;
  padding: 0 20px;
  border-bottom: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--ink-3);
}

.frame-topbar strong {
  color: var(--ink);
}

.interactive-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
}

.frame-body {
  padding: 18px 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.frame-kpis {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: 12px;
  overflow: hidden;
}

.fk-cell {
  padding: 14px 16px;
  border-right: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.fk-cell:last-child { border-right: 0; }
.fk-cell span { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--ink-3); font-weight: 600; }
.fk-cell strong { font-family: var(--font-display); font-size: 20px; font-weight: 800; letter-spacing: -0.02em; }
.fk-cell em { font-style: normal; font-size: 11px; color: var(--ink-3); }
.fk-cell em.pos { color: var(--pos); font-weight: 600; }
.fk-cell em.warn { color: var(--warn); font-weight: 600; }

.sim-bar {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: 12px;
  padding: 14px 18px;
}

.sim-bar-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  font-size: 13px;
}

.sim-limits {
  font-size: 11.5px;
  color: var(--ink-3);
}

.sim-slider {
  width: 100%;
  accent-color: #10b981;
  cursor: pointer;
}

.sim-ticks {
  display: flex;
  justify-content: space-between;
  font-size: 10.5px;
  color: var(--ink-3);
  margin-top: 4px;
}

.sim-ticks .peak {
  color: var(--brand);
  font-weight: 700;
}

.frame-split {
  display: grid;
  grid-template-columns: 1.12fr 0.88fr;
  gap: 14px;
}

.frame-card {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: 12px;
  padding: 15px 16px;
}

.fc-head {
  margin-bottom: 10px;
}

.fc-head strong {
  display: block;
  font-size: 13px;
}

.fc-head span {
  font-size: 11.5px;
  color: var(--ink-3);
}

.fc-svg {
  width: 100%;
  height: 116px;
  display: block;
  color: var(--ink);
}

.fc-chat {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 12px;
}

.fc-msg {
  padding: 8px 11px;
  border-radius: 9px;
  line-height: 1.45;
}

.fc-msg.user {
  align-self: flex-end;
  background: var(--brand-solid);
  color: #ffffff;
}

.fc-msg.bot {
  background: var(--bg-subtle);
  border: 1px solid var(--hairline);
  color: var(--ink);
}

.fc-approve {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 11px;
  border-radius: 8px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  font-size: 11.5px;
  font-weight: 600;
}

.fc-approve-btn {
  padding: 3px 9px;
  border-radius: 5px;
  background: var(--brand-solid);
  color: #ffffff;
  font-size: 11px;
  cursor: pointer;
}

/* Bento */
.bento-section { margin-bottom: 76px; }
.section-intro { max-width: 560px; margin-bottom: 26px; }
.kicker { display: block; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--brand); margin-bottom: 6px; }
.section-intro h2, .steps-intro h2 { font-size: 30px; font-weight: 800; line-height: 1.15; letter-spacing: -0.03em; }

.bento-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}

.bento-cell {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-md);
  padding: 24px;
  box-shadow: var(--shadow-sm);
  transition: border-color 0.16s, transform 0.16s;
}

.bento-cell:hover {
  border-color: var(--brand-border);
  transform: translateY(-2px);
}

.bento-icon {
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  display: grid;
  place-items: center;
  margin-bottom: 14px;
}

.bento-cell h3 { font-size: 15.5px; font-weight: 700; margin-bottom: 6px; }
.bento-cell p { font-size: 13px; line-height: 1.55; color: var(--ink-2); }

.steps-panel {
  padding: 36px;
  border-radius: var(--radius-lg);
  display: grid;
  grid-template-columns: 0.9fr 1.1fr;
  gap: 48px;
}

.steps-intro p { margin-top: 12px; font-size: 13.5px; line-height: 1.6; color: var(--ink-2); }
.steps-list { list-style: none; display: flex; flex-direction: column; }
.steps-list li { display: flex; gap: 16px; padding: 15px 0; border-bottom: 1px solid var(--hairline); }
.steps-list li:first-child { padding-top: 0; }
.steps-list li:last-child { border-bottom: 0; padding-bottom: 0; }

.step-idx {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  color: var(--brand);
  font-size: 11.5px;
  font-weight: 700;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.steps-list strong { display: block; font-size: 14px; margin-bottom: 2px; }
.steps-list p { font-size: 13px; color: var(--ink-2); }

.pub-footer { border-top: 1px solid var(--hairline); background: var(--bg-subtle); }
.pub-footer-inner { max-width: 1220px; margin: 0 auto; padding: 20px 24px; display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.footer-copy { font-size: 12px; color: var(--ink-3); }

@media (max-width: 960px) {
  .app-frame { grid-template-columns: 1fr; }
  .frame-rail, .pub-links { display: none; }
  .frame-kpis { grid-template-columns: 1fr 1fr; }
  .frame-split, .bento-grid, .steps-panel { grid-template-columns: 1fr; }
}
</style>
