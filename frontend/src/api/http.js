import axios from 'axios'
import { ElMessage } from 'element-plus'

const TOKEN_KEY = 'mm_token'
let unauthorizedHandler = null

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

const http = axios.create({
  baseURL: '/api',
  timeout: 30000
})

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

function failWith(message, status, data, silent = false) {
  const text = message || (status === 401 ? '登录已过期，请重新登录' : '请求失败')
  if (!silent) ElMessage.error(text)
  const err = new Error(text)
  err.status = status
  err.data = data
  return err
}

http.interceptors.response.use(
  (response) => {
    const config = response.config || {}
    if (config.responseType === 'blob') return response

    const body = response.data
    if (body && typeof body === 'object' && !Array.isArray(body)) {
      if ('code' in body) {
        const code = Number(body.code)
        if (code !== 0 && code !== 200) {
          const err = failWith(body.message, response.status, body)
          err.code = code
          err.extra = body.extra
          return Promise.reject(err)
        }
        return 'data' in body ? body.data : body
      }
      if ('success' in body && body.success === false) {
        return Promise.reject(failWith(body.message, response.status, body))
      }
      if ('success' in body) return 'data' in body ? body.data : body
    }
    return body
  },
  (error) => {
    const status = error.response ? error.response.status : 0
    const data = error.response ? error.response.data : null
    const message =
      (data && (data.message || data.error)) ||
      (status === 401
        ? '登录已过期，请重新登录'
        : status === 403
          ? '没有权限执行该操作'
          : status === 0
            ? '无法连接服务器，请确认后端已启动'
            : '请求失败')
    if (status === 401) {
      clearToken()
      if (typeof unauthorizedHandler === 'function') unauthorizedHandler()
    }
    return Promise.reject(failWith(message, status, data))
  }
)

export default http