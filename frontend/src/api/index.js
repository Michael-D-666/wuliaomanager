import http from './http'
import { listOf, pick, toNumber } from '@/utils/format'

/* ---------------- 认证 ---------------- */
export const authApi = {
  login: (payload) => http.post('/auth/login', payload),
  me: () => http.get('/auth/me'),
  logout: () => http.post('/auth/logout'),
  changePassword: (payload) => http.post('/auth/password', payload)
}

/* ---------------- 元数据 ---------------- */
export const metaApi = {
  get: () => http.get('/meta')
}

/* ---------------- 项目 ---------------- */
export const projectApi = {
  list: (params) => http.get('/projects', { params })
}

/* ---------------- 看板 ---------------- */
export const dashboardApi = {
  personal: () => http.get('/dashboard/personal'),
  project: (projectId) => http.get('/dashboard/project', { params: { project_id: projectId } }),
  global: () => http.get('/dashboard/global')
}

/* ---------------- 物料字典 ---------------- */
export const materialApi = {
  list: (params) => http.get('/materials', { params }),
  create: (payload) => http.post('/materials', payload)
}

/* ---------------- 借料申请 ---------------- */
export const requestApi = {
  list: (params) => http.get('/requests', { params }),
  detail: (id) => http.get(`/requests/${id}`),
  create: (payload) => http.post('/requests', payload),
  sns: (id) => http.get(`/requests/${id}/sns`),
  cancel: (id, payload) => http.post(`/requests/${id}/withdraw`, payload || {}),
  lend: (id, payload) => http.post(`/requests/${id}/lend`, payload),
  reject: (id, payload) => http.post(`/requests/${id}/reject`, payload),
  returnNotice: (id, payload) => http.post(`/requests/${id}/notice-return`, payload),
  confirmReturn: (id, payload) => http.post(`/requests/${id}/return`, payload)
}

/* ---------------- 待办中心（复用申请列表接口的 scope） ---------------- */
export const todoApi = {
  list: (params) => http.get('/requests', { params })
}

/* ---------------- 我的借用 ---------------- */
export const myApi = {
  borrowings: (params) => http.get('/my/borrowings', { params })
}

/* ---------------- 项目物料清单 BOM（列表取 /stock，变更取 /bom/changes） ---------------- */
export const bomApi = {
  list: (params) => http.get('/stock', { params }),
  createRow: (payload) => http.post('/bom', payload),
  updateRow: (id, payload) => http.put(`/bom/${id}`, payload),
  deleteRow: (id) => http.delete(`/bom/${id}`),
  changes: (params) => http.get('/bom/changes', { params }),
  importCsv: (formData) =>
    http.post('/bom/import', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  templateUrl: '/api/bom/template'
}

/* ---------------- 库存 / SN ---------------- */
export const stockApi = {
  list: (params) => http.get('/stock', { params })
}

export const snApi = {
  list: (params) => http.get('/sn', { params })
}

/* ---------------- 入库单 ---------------- */
export const inboundApi = {
  list: (params) => http.get('/inbound', { params }),
  detail: (id) => http.get(`/inbound/${id}`),
  create: (payload) => http.post('/inbound', payload)
}

/* ---------------- 库存流水 ---------------- */
export const txnApi = {
  list: (params) => http.get('/txns', { params })
}

/* ---------------- 调整单 ---------------- */
export const adjustmentApi = {
  list: (params) => http.get('/adjustments', { params }),
  create: (payload) => http.post('/adjustments', payload)
}

/* ---------------- 报表 ---------------- */
export const reportApi = {
  borrowDetail: (params) => http.get('/reports/borrow-detail', { params }),
  aging: (params) => http.get('/reports/aging', { params }),
  summary: (params) => http.get('/reports/summary', { params })
}

/* ---------------- 通知 ---------------- */
export const notificationApi = {
  list: (params) => http.get('/notifications', { params }),
  markRead: (id) => http.post(`/notifications/${id}/read`, {}),
  markAllRead: () => http.post('/notifications/read-all', {}),
  unreadCount: async () => {
    const data = await http.get('/notifications', {
      params: { unread_only: 1, page: 1, page_size: 1 }
    })
    if (data && typeof data === 'object' && !Array.isArray(data)) {
      const direct = pick(data, ['unread', 'unread_count', 'unreadCount'])
      if (direct !== undefined) return toNumber(direct, 0)
      const total = pick(data, ['total', 'count', 'total_count'])
      if (total !== undefined) return toNumber(total, 0)
      return listOf(data).filter((n) => !n.is_read).length
    }
    return Array.isArray(data) ? data.filter((n) => !n.is_read).length : 0
  }
}

/* ---------------- 管理端 ---------------- */
export const adminApi = {
  users: (params) => http.get('/admin/users', { params }),
  createUser: (payload) => http.post('/admin/users', payload),
  updateUser: (id, payload) => http.put(`/admin/users/${id}`, payload),
  resetPassword: (id, payload) =>
    http.put(`/admin/users/${id}`, { password: payload.password || payload.new_password }),
  departments: (params) => http.get('/admin/departments', { params }),
  createDepartment: (payload) => http.post('/admin/departments', payload),
  updateDepartment: (id, payload) => http.put(`/admin/departments/${id}`, payload),
  projects: (params) => http.get('/admin/projects', { params }),
  createProject: (payload) => http.post('/admin/projects', payload),
  updateProject: (id, payload) => http.put(`/admin/projects/${id}`, payload),
  members: (id) => http.get(`/admin/projects/${id}/members`),
  addMember: (id, payload) => http.post(`/admin/projects/${id}/members`, payload),
  removeMember: (id, userId) => http.delete(`/admin/projects/${id}/members/${userId}`),
  setPm: (id, userId, payload) =>
    http.post(`/admin/projects/${id}/members`, { user_id: userId, is_pm: true, ...(payload || {}) }),
  params: () => http.get('/admin/params'),
  saveParams: (payload) => http.put('/admin/params', payload),
  runJob: (payload) => http.post('/admin/jobs/run', payload),
  logs: (params) => http.get('/admin/logs', { params }),
  jobsLogs: () => http.get('/admin/jobs/logs')
}

/* ---------------- 文件下载（CSV / 模板） ---------------- */
function filenameFromHeaders(headers, fallback) {
  const raw = headers && (headers['content-disposition'] || headers['Content-Disposition'])
  if (!raw) return fallback
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(raw)
  if (utf8) {
    try {
      return decodeURIComponent(utf8[1])
    } catch (e) {
      return utf8[1]
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(raw)
  return plain ? plain[1] : fallback
}

export async function downloadFile(url, params, fallbackName, options = {}) {
  const response = await http.get(url, {
    params,
    responseType: 'blob',
    timeout: 60000
  })
  const headers = response.headers || {}
  const contentType = headers['content-type'] || 'text/csv;charset=utf-8'
  const name = filenameFromHeaders(headers, fallbackName)
  let blob = response.data
  const isText = /csv|text|plain/i.test(contentType)
  if (isText && blob && typeof blob.arrayBuffer === 'function') {
    const buffer = await blob.arrayBuffer()
    const bytes = new Uint8Array(buffer)
    const hasBom = bytes.length >= 3 && bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf
    blob = hasBom
      ? new Blob([buffer], { type: contentType })
      : new Blob([new Uint8Array([0xef, 0xbb, 0xbf]), buffer], { type: contentType })
  }
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = name
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  setTimeout(() => URL.revokeObjectURL(objectUrl), 2000)
  if (options.notify) options.notify(name)
  return name
}

export function downloadReport(kind, params, filename) {
  const names = {
    'borrow-detail': '在借未还明细',
    aging: '在借时长排行',
    summary: '项目汇总'
  }
  return downloadFile(
    `/reports/${kind}`,
    { ...params, export: 1 },
    filename || `${names[kind] || '报表'}.csv`
  )
}

export default {
  auth: authApi,
  meta: metaApi,
  projects: projectApi,
  dashboard: dashboardApi,
  materials: materialApi,
  requests: requestApi,
  todos: todoApi,
  my: myApi,
  bom: bomApi,
  stock: stockApi,
  sn: snApi,
  inbound: inboundApi,
  txns: txnApi,
  adjustments: adjustmentApi,
  reports: reportApi,
  notifications: notificationApi,
  admin: adminApi,
  downloadFile,
  downloadReport
}
