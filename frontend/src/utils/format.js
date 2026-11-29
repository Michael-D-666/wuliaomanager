import dayjs from 'dayjs'

export function isEmpty(v) {
  return v === null || v === undefined || v === ''
}

export function fmtDate(v, pattern = 'YYYY-MM-DD HH:mm') {
  if (isEmpty(v)) return '—'
  const d = dayjs(v)
  return d.isValid() ? d.format(pattern) : '—'
}

export function fmtDay(v) {
  return fmtDate(v, 'YYYY-MM-DD')
}

export function fmtDateTime(v) {
  return fmtDate(v, 'YYYY-MM-DD HH:mm')
}

export function fmtInt(v) {
  if (isEmpty(v)) return '—'
  const n = Number(v)
  return Number.isFinite(n) ? String(Math.round(n)) : '—'
}

export function fmtText(v) {
  return isEmpty(v) ? '—' : String(v)
}

export function fmtPercent(v) {
  if (isEmpty(v)) return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return `${Math.round(n)}%`
}

export function toNumber(v, fallback = 0) {
  const n = Number(v)
  return Number.isFinite(n) ? n : fallback
}

/** 从对象中取第一个存在的字段值 */
export function pick(obj, keys, fallback = undefined) {
  if (!obj || typeof obj !== 'object') return fallback
  for (const key of keys) {
    if (obj[key] !== undefined && obj[key] !== null) return obj[key]
  }
  return fallback
}

/** 列表接口返回归一化：支持数组 / {items:[...]} / {list:[...]} / {rows:[...]} 等形状 */
export function listOf(data, key) {
  if (!data) return []
  if (Array.isArray(data)) return data
  if (key && Array.isArray(data[key])) return data[key]
  for (const k of ['items', 'list', 'rows', 'records', 'data', 'results']) {
    if (Array.isArray(data[k])) return data[k]
  }
  return []
}

export function totalOf(data, fallback) {
  if (!data) return 0
  if (Array.isArray(data)) return data.length
  const raw = pick(data, ['total', 'count', 'total_count', 'totalCount'])
  if (raw !== undefined) return toNumber(raw, 0)
  if (data.pagination && data.pagination.total !== undefined) return toNumber(data.pagination.total, 0)
  return fallback === undefined ? listOf(data).length : fallback
}

/** 生成幂等键，防止重复提交 */
export function idempotencyKey() {
  const rand = Math.random().toString(16).slice(2, 10)
  return `${Date.now().toString(16)}-${rand}`
}

export function snList(v) {
  if (!v) return []
  if (Array.isArray(v)) return v.filter(Boolean)
  return String(v)
    .split(/[\s,;，；\n]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

/** 近 N 天的日期数组（YYYY-MM-DD） */
export function lastDays(n) {
  const days = []
  for (let i = n - 1; i >= 0; i -= 1) days.push(dayjs().subtract(i, 'day').format('YYYY-MM-DD'))
  return days
}

export function trendSeries(trend) {
  const rows = Array.isArray(trend) ? trend : []
  return {
    dates: rows.map((r) => r.date || r.day || ''),
    lent: rows.map((r) => toNumber(pick(r, ['lend', 'lent', 'borrowed', 'lend_count', 'out']))),
    returned: rows.map((r) => toNumber(pick(r, ['return', 'returned', 'return_count', 'back'])))
  }
}

export function toQueryDate(v) {
  if (!v) return undefined
  if (Array.isArray(v)) return undefined
  return v
}
