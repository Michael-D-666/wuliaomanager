<template>
  <div class="mm-page">
    <PageHeader title="系统参数" subtitle="参数保存后对新单据与新看板刷新生效">
      <template #actions>
        <el-button @click="load" :loading="loading">重新加载</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存参数</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <div class="card" v-loading="loading">
      <div class="card-title">
        <span>参数列表</span>
        <span class="sub">来源 GET /api/admin/params</span>
      </div>
      <el-empty v-if="!rows.length && !loading" description="暂无参数" :image-size="80" />
      <el-form v-else label-width="220px">
        <el-form-item v-for="row in rows" :key="row.key" :label="row.label">
          <el-switch v-if="row.type === 'bool'" v-model="row.boolValue" />
          <el-input-number
            v-else-if="row.type === 'number'"
            v-model="row.numberValue"
            :min="0"
            :max="999999"
            style="width: 200px"
          />
          <el-input v-else v-model="row.textValue" style="width: 320px" />
          <span v-if="row.description" class="muted" style="margin-left: 12px; font-size: 12px">
            {{ row.description }}
          </span>
          <span class="muted" style="margin-left: 12px; font-size: 12px">（{{ row.key }}）</span>
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <div class="card-title">
        <span>手动运行定时任务</span>
        <span class="sub">用于验证超时退回与提醒逻辑，任务幂等</span>
      </div>
      <div class="filter-bar">
        <el-select v-model="job" placeholder="选择任务" style="width: 260px">
          <el-option v-for="item in jobOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-button type="primary" :loading="jobRunning" :disabled="!job" @click="runJob">运行</el-button>
        <span v-if="jobResult" class="muted">执行结果：影响 {{ jobResult.affected || 0 }} 条{{ detailText(jobResult.detail) }}</span>
      </div>
    </div>
    <div class="card">
      <div class="card-title">
        <span>定时任务执行记录</span>
        <span class="sub">最近 50 条（GET /api/admin/jobs/logs）</span>
      </div>
      <div class="filter-bar">
        <el-button :loading="jobsLoading" @click="loadJobs">刷新</el-button>
        <span class="muted">共 {{ jobsTotal }} 条记录</span>
      </div>
      <el-table :data="jobRuns" v-loading="jobsLoading" size="small" style="margin-top: 12px">
        <el-table-column label="任务" width="190">
          <template #default="{ row }">{{ jobLabel(row.job) }}</template>
        </el-table-column>
        <el-table-column label="影响条数" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(row.affected) }}</template>
        </el-table-column>
        <el-table-column label="说明" min-width="240" show-overflow-tooltip>
          <template #default="{ row }">{{ row.detail || '—' }}</template>
        </el-table-column>
        <el-table-column label="执行时间" width="160">
          <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无任务执行记录" :image-size="80" />
        </template>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { adminApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, toNumber, totalOf } from '@/utils/format'

const meta = useMetaStore()

const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const job = ref('')
const jobRunning = ref(false)
const jobResult = ref(null)
const jobRuns = ref([])
const jobsTotal = ref(0)
const jobsLoading = ref(false)

const jobOptions = computed(() => meta.jobOptions)

const LABELS = {
  request_timeout_days: '申请超时退回天数（天）',
  timeout_days: '申请超时退回天数（天）',
  return_remind_days: '归还确认提醒间隔（天）',
  return_remind_interval_days: '归还确认提醒间隔（天）',
  remind_interval_days: '提醒间隔（天）',
  borrow_remind_days: '在借提醒间隔（天）',
  refresh_seconds: '看板刷新秒数',
  dashboard_refresh_seconds: '看板刷新秒数',
  bom_limit_enforce: '清单总量硬性限制',
  smtp_enabled: '启用邮件通知',
  smtp_host: 'SMTP 服务器',
  smtp_port: 'SMTP 端口',
  smtp_user: 'SMTP 账号'
}

function detectType(key) {
  if (/enabled|enforce|flag|switch|smtp_ssl/i.test(key)) return 'bool'
  if (/days|seconds|interval|minutes|hours|count|limit|port/i.test(key)) return 'number'
  return 'text'
}

function truthy(value) {
  return ['1', 'true', 'yes', 'on'].includes(String(value).toLowerCase())
}

function buildRows(data) {
  let list = []
  if (Array.isArray(data)) {
    list = data
  } else if (data && typeof data === 'object') {
    const source = data.params && typeof data.params === 'object' ? data.params : data
    list = Object.keys(source).map((key) => ({ key, value: source[key], label: key, description: '' }))
  }
  return list.map((item) => {
    const key = item.key || item.name
    const type = detectType(key)
    const value = item.value
    return {
      key,
      label: LABELS[key] || item.label || key,
      description: item.description || '',
      type,
      raw: value,
      boolValue: truthy(value),
      numberValue: toNumber(value, 0),
      textValue: value === undefined || value === null ? '' : String(value)
    }
  })
}

async function load() {
  loading.value = true
  try {
    const data = await adminApi.params()
    rows.value = buildRows(data)
    error.value = ''
  } catch (err) {
    rows.value = []
    error.value = err && err.message ? `参数加载失败：${err.message}` : '参数加载失败'
  } finally {
    loading.value = false
  }
}

async function save() {
  const payload = {}
  for (const row of rows.value) {
    if (row.type === 'bool') payload[row.key] = row.boolValue ? '1' : '0'
    else if (row.type === 'number') payload[row.key] = String(toNumber(row.numberValue, 0))
    else payload[row.key] = row.textValue
  }
  if (!Object.keys(payload).length) {
    ElMessage.warning('没有可保存的参数')
    return
  }
  saving.value = true
  try {
    await adminApi.saveParams(payload)
    ElMessage.success('参数已保存')
    await meta.ensure(true)
    load()
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    saving.value = false
  }
}

function detailText(detail) {
  if (!detail) return ''
  if (typeof detail === 'string') return '，' + detail
  try {
    return '，' + JSON.stringify(detail)
  } catch (e) {
    return ''
  }
}

function jobLabel(value) {
  if (!value) return '—'
  const found = jobOptions.value.find((item) => item.value === value)
  return found ? `${found.label}（${value}）` : value
}

async function loadJobs() {
  jobsLoading.value = true
  try {
    const data = await adminApi.jobsLogs()
    jobRuns.value = listOf(data)
    jobsTotal.value = totalOf(data, jobRuns.value.length)
  } catch (err) {
    jobRuns.value = []
    jobsTotal.value = 0
  } finally {
    jobsLoading.value = false
  }
}

async function runJob() {
  jobRunning.value = true
  jobResult.value = null
  try {
    const data = await adminApi.runJob({ job: job.value })
    jobResult.value = data && typeof data === 'object' ? data : { affected: data }
    ElMessage.success('任务已执行')
    await loadJobs()
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    jobRunning.value = false
  }
}

onMounted(() => {
  load()
  loadJobs()
  if (!meta.loaded) {
    meta.ensure().catch(() => {})
  }
})
</script>

