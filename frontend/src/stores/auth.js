import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import api from '@/services/api'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(null)
  const user = ref(null)

  const isAuthenticated = computed(() => !!token.value)
  const role = computed(() => user.value?.role || (user.value?.is_admin ? 'admin' : 'owner'))
  const isAdmin = computed(() => role.value === 'admin')
  const isOwner = computed(() => role.value === 'owner')
  const isEmployee = computed(() => role.value === 'employee')
  const canManage = computed(() => role.value === 'admin' || role.value === 'owner')

  function setToken() {
    token.value = true
  }

  function logout() {
    token.value = null
    user.value = null
    api.post('/auth/logout').catch(() => {})
  }

  async function fetchUser() {
    try {
      const response = await api.get('/auth/me')
      user.value = response.data
      token.value = true
    } catch {
      logout()
    }
  }

  async function updateProfile(payload) {
    const response = await api.put('/auth/profile', payload)
    user.value = response.data
    return response.data
  }

  async function changePassword(payload) {
    const response = await api.put('/auth/password', payload)
    if (response.data?.user) {
      user.value = response.data.user
    }
    return response.data
  }

  return {
    token,
    user,
    role,
    isAdmin,
    isOwner,
    isEmployee,
    canManage,
    isAuthenticated,
    setToken,
    logout,
    fetchUser,
    updateProfile,
    changePassword,
  }
})
