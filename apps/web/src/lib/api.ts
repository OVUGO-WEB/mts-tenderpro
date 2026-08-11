import axios from 'axios'

const api = axios.create({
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
      if (!window.location.pathname.includes('/login')) window.location.href = '/login'
    }
    if (err.response?.status === 429) {
      const toast = (window as any).__tenderproToast
      if (toast) toast('Too many requests. Please wait a moment.', 'warning')
    }
    if (err.response?.status >= 500) {
      const toast = (window as any).__tenderproToast
      if (toast) toast('Server error. Please try again later.', 'error')
    }
    return Promise.reject(err)
  }
)

export default api
