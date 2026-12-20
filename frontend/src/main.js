import { createApp } from 'vue'
import { createPinia } from 'pinia'
import naive from 'naive-ui'
import router from './router'
import App from './App.vue'
import './assets/main.css'

const app = createApp(App)

app.config.errorHandler = (err, _instance, info) => {
  console.error('[Yukti UI Error]', { info, requestId: err?.requestId || null, error: err })
  if (typeof window !== 'undefined' && window.Sentry?.captureException) {
    window.Sentry.captureException(err, { extra: { vueInfo: info, requestId: err?.requestId } })
  }
}

app.use(createPinia())
app.use(router)
app.use(naive)
app.mount('#app')
