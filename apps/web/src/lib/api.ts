import axios from 'axios'

const api = axios.create({
  // Relative URL lets Vite dev proxy (and E2B preview) forward /api → API server
  // VITE_API_URL can override for production (e.g. https://api.example.com)
  baseURL: import.meta.env.VITE_API_URL || '',
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('tenderpro_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('tenderpro_token')
      // Don't redirect if on login
      if (!window.location.pathname.includes('/login')) window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api
