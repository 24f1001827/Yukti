import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || (import.meta.env.PROD ? '/api' : 'http://localhost:8000'),
  withCredentials: true,
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const reqId = error?.response?.headers?.['x-request-id']
    if (reqId) {
      error.requestId = reqId
    }
    return Promise.reject(error)
  }
)

export default api
