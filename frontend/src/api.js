import axios from 'axios'
import { ElMessage } from 'element-plus'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000/api/v1',
  timeout: 60000,
})

api.interceptors.request.use(config => {
  const token = localStorage.getItem('zy_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

let onUnauthorized = null
export function setUnauthorizedHandler(fn) { onUnauthorized = fn }

function detailOf(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return `参数不合法：${detail[0].msg}`
  if (error.code === 'ECONNABORTED') return '请求超时，请稍后重试'
  if (!error.response) return '无法连接后端服务，请确认服务已启动'
  return `请求失败（${error.response.status}）`
}

api.interceptors.response.use(
  response => response,
  error => {
    const message = detailOf(error)
    if (error.response?.status === 401) {
      onUnauthorized?.()
    } else if (!error.config?.silent) {
      ElMessage({ message, type: 'error', grouping: true, duration: 4500 })
    }
    error.friendlyMessage = message
    return Promise.reject(error)
  },
)

export default api