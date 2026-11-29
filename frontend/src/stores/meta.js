import { defineStore } from 'pinia'
import { metaApi, projectApi } from '@/api'
import { listOf, pick, toNumber } from '@/utils/format'

export const DEFAULT_STATUS_OPTIONS = [
  { value: 'draft', label: '草稿' },
  { value: 'pending', label: '待 PM 确认' },
  { value: 'partial_lent', label: '部分借出' },
  { value: 'lent', label: '已借出' },
  { value: 'pending_return', label: '待 PM 确认归还' },
  { value: 'partial_returned', label: '部分归还' },
  { value: 'returned', label: '已归还' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'timed_out', label: '已退回' },
  { value: 'cancelled', label: '已取消' }
]

export const DEFAULT_SN_STATUS_OPTIONS = [
  { value: 'in_stock', label: '在库' },
  { value: 'borrowed', label: '借出' }
]

export const DEFAULT_TXN_TYPE_OPTIONS = [
  { value: 'inbound', label: '入库' },
  { value: 'lend', label: '借出' },
  { value: 'return', label: '归还' },
  { value: 'reverse', label: '冲正' },
  { value: 'adjust', label: '调整' }
]

function normalizeOptions(raw, fallback) {
  const list = listOf(raw)
  if (!list.length) return fallback
  return list
    .map((item) => {
      if (typeof item === 'string') return { value: item, label: item }
      return {
        value: pick(item, ['value', 'code', 'key', 'status'], ''),
        label: pick(item, ['label', 'name', 'title'], pick(item, ['value', 'code', 'key'], ''))
      }
    })
    .filter((item) => item.value !== '')
}

export const useMetaStore = defineStore('meta', {
  state: () => ({
    loaded: false,
    loading: null,
    error: '',
    raw: null,
    projects: [],
    asOf: '',
    jobs: []
  }),
  getters: {
    statuses: (state) =>
      normalizeOptions(
        state.raw && (state.raw.statuses || state.raw.request_statuses),
        DEFAULT_STATUS_OPTIONS
      ),
    snStatuses: (state) =>
      normalizeOptions(state.raw && (state.raw.sn_statuses || state.raw.snStatuses), DEFAULT_SN_STATUS_OPTIONS),
    txnTypes: (state) =>
      normalizeOptions(state.raw && (state.raw.txn_types || state.raw.txnTypes), DEFAULT_TXN_TYPE_OPTIONS),
    params: (state) => (state.raw && (state.raw.params || state.raw.system_params)) || {},
    refreshSeconds: (state) => {
      const params = (state.raw && (state.raw.params || state.raw.system_params)) || {}
      const value = pick(params, ['dashboard_refresh_seconds', 'refresh_seconds', 'dashboard_refresh_interval'])
      if (value === undefined) return toNumber(state.raw && state.raw.refresh_seconds, 300)
      return toNumber(value, 300)
    },
    jobOptions: (state) => {
      const list = listOf(state.raw && (state.raw.jobs || state.raw.job_options))
      if (list.length) {
        return list.map((item) =>
          typeof item === 'string' ? { value: item, label: item } : { value: item.value || item.code || item.job || item.name, label: item.label || item.name || item.job }
        )
      }
      return [
        { value: 'timeout', label: '申请超时退回' },
        { value: 'in_borrow_remind', label: '在借提醒' },
        { value: 'return_remind', label: '归还确认提醒' },
        { value: 'all', label: '全部任务' }
      ]
    },
    statusLabel() {
      return (value) => {
        const found = this.statuses.find((item) => item.value === value)
        return found ? found.label : value
      }
    },
    projectOptions: (state) =>
      state.projects.map((p) => ({ value: p.id, label: p.name || p.code || `项目 ${p.id}` }))
  },
  actions: {
    setAsOf(value) {
      this.asOf = value || ''
    },
    async ensure(force = false) {
      if (this.loaded && !force) return this.raw
      if (this.loading) return this.loading
      this.loading = (async () => {
        try {
          const data = await metaApi.get()
          this.raw = data || {}
          const projects = listOf(data && (data.projects || data.my_projects))
          if (projects.length) {
            this.projects = projects
          } else if (!this.projects.length) {
            await this.loadProjects()
          }
          this.loaded = true
          this.error = ''
          return this.raw
        } catch (err) {
          this.error = err && err.message ? err.message : '基础数据加载失败'
          throw err
        } finally {
          this.loading = null
        }
      })()
      return this.loading
    },
    async loadProjects() {
      const data = await projectApi.list({ page: 1, page_size: 200 })
      this.projects = listOf(data, 'projects')
      return this.projects
    },
    async refreshProjects() {
      try {
        await this.loadProjects()
      } catch (err) {
        /* 保持原有项目列表 */
      }
      return this.projects
    }
  }
})
