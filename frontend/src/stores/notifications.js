import { defineStore } from 'pinia'
import api from '@/services/api'

export const useNotificationsStore = defineStore('notifications', {
  state: () => ({
    items: [],
    unreadCount: 0,
    emailEnabled: false,
    loading: false,
  }),

  actions: {
    async fetchNotifications() {
      this.loading = true
      try {
        const res = await api.get('/notifications')
        this.items = res.data.items || []
        this.unreadCount = res.data.unread_count || 0
        this.emailEnabled = Boolean(res.data.email_enabled)
      } catch {
        // ignore background poll failures
      } finally {
        this.loading = false
      }
    },

    async checkInventory() {
      await api.post('/notifications/check-inventory')
      await this.fetchNotifications()
    },

    async markRead(id) {
      await api.post(`/notifications/${id}/read`)
      await this.fetchNotifications()
    },

    async markAllRead() {
      await api.post('/notifications/read-all')
      await this.fetchNotifications()
    },

    async dismiss(id) {
      await api.delete(`/notifications/${id}`)
      await this.fetchNotifications()
    },
  },
})
