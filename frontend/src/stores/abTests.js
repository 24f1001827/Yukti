import { defineStore } from 'pinia'
import api from '@/services/api'

export const useABTestsStore = defineStore('abTests', {
  state: () => ({
    tests: [],
    loading: false,
  }),

  actions: {
    async fetchTests() {
      this.loading = true
      try {
        const res = await api.get('/ab-tests')
        this.tests = res.data || []
      } finally {
        this.loading = false
      }
    },

    async createTest(payload) {
      const res = await api.post('/ab-tests', payload)
      await this.fetchTests()
      return res.data
    },

    async switchVariant(id, activeVariant, applyPrice = true) {
      const res = await api.post(`/ab-tests/${id}/switch-variant`, {
        active_variant: activeVariant,
        apply_price_to_product: applyPrice,
      })
      await this.fetchTests()
      return res.data
    },

    async completeTest(id, winner = null, applyWinnerPrice = true) {
      const res = await api.post(`/ab-tests/${id}/complete`, {
        winner,
        apply_winner_price: applyWinnerPrice,
      })
      await this.fetchTests()
      return res.data
    },

    async deleteTest(id) {
      await api.delete(`/ab-tests/${id}`)
      await this.fetchTests()
    },
  },
})
