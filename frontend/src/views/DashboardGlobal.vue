<template>
  <div class="mm-page">
    <PageHeader title="总看板" :subtitle="asOfText">
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <div class="grid-cards" v-loading="loading">
      <StatCard label="项目数" :value="totals.projects" unit="个" hint="系统内项目总数" />
      <StatCard label="料号数" :value="totals.materials" unit="个" hint="物料字典料号数" />
      <StatCard label="SN 总数" :value="totals.sns" unit="片" hint="序列号台账总片数" />
      <StatCard
        label="在借总量"
        :value="totals.borrowed"
        unit="件"
        hint="所有项目已借出未归还"
        tone="primary"
        clickable
        @click="$router.push('/reports')"
      />
    </div>

    <div class="card">
      <div class="card-title">
        <span>项目对比排行</span>
        <span class="sub">按在借量倒序</span>
      </div>
      <el-table :data="ranking" v-loading="loading" size="small">
        <el-table-column type="index" label="#" width="50" />
        <el-table-column prop="project_name" label="项目" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ pick(row, ['project_name', 'name'], '—') }}</template>
        </el-table-column>
        <el-table-column label="在借量" width="100" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['borrowed_qty', 'borrowed'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="清单占用率" width="170">
          <template #default="{ row }">
            <el-progress
              :percentage="usageRate(row)"
              :stroke-width="8"
              :color="usageColor(usageRate(row))"
              :format="(p) => `${p}%`"
            />
          </template>
        </el-table-column>
        <el-table-column label="待确认积压" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['pending_count', 'pending_lend', 'backlog'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="超时退回" width="100" align="right">
          <template #default="{ row }">
            <span :class="{ 'danger-text': toNumber(pick(row, ['timed_out', 'timeout_returns', 'timeout_count'], 0)) > 0 }">
              {{ fmtInt(pick(row, ['timed_out', 'timeout_returns', 'timeout_count'], 0)) }}
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无项目数据" :image-size="70" />
        </template>
      </el-table>
    </div>

    <div class="card">
      <div class="card-title">
        <span>各项目在借量对比</span>
        <span class="sub">件</span>
      </div>
      <el-empty v-if="!ranking.length && !loading" description="暂无对比数据" :image-size="70" />
      <TrendChart
        v-else
        type="bar"
        :categories="ranking.map((r) => pick(r, ['project_name', 'name'], '—'))"
        :series="[{ name: '在借量', data: ranking.map((r) => toNumber(pick(r, ['borrowed_qty', 'borrowed'], 0))) }]"
        :height="280"
        :loading="loading"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import TrendChart from '@/components/TrendChart.vue'
import { dashboardApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, toNumber } from '@/utils/format'

const meta = useMetaStore()
const raw = ref(null)
const loading = ref(false)
const error = ref('')
let timer = null

const asOfText = computed(() => {
  const value = pick(raw.value || {}, ['as_of', 'asOf', 'server_time', 'generated_at'])
  return value ? `数据截至 ${fmtDateTime(value)}` : '点击刷新获取最新数据'
})

const totals = computed(() => {
  const data = raw.value || {}
  const source = data.totals || data.global || data.overview || {}
  return {
    projects: toNumber(pick(source, ['projects', 'project_count'])),
    materials: toNumber(pick(source, ['materials', 'material_count', 'pn_count'])),
    sns: toNumber(pick(source, ['sns', 'sn_count', 'sn_total'])),
    borrowed: toNumber(pick(source, ['borrowed_qty', 'borrowed', 'borrowed_total']))
  }
})

const ranking = computed(() => {
  const data = raw.value || {}
  const rows = listOf(data, 'ranking').length
    ? listOf(data, 'ranking')
    : listOf(data, 'projects').length
      ? listOf(data, 'projects')
      : listOf(data, 'project_ranking')
  return [...rows].sort(
    (a, b) => toNumber(pick(b, ['borrowed_qty', 'borrowed'], 0)) - toNumber(pick(a, ['borrowed_qty', 'borrowed'], 0))
  )
})

function usageRate(row) {
  const rawValue = pick(row, ['list_usage_rate', 'usage_rate', 'list_usage', 'occupancy_rate'], 0)
  const n = toNumber(rawValue, 0)
  const percent = n <= 1 ? n * 100 : n
  return Math.min(Math.max(Math.round(percent), 0), 100)
}

function usageColor(percent) {
  if (percent >= 90) return '#dc2626'
  if (percent >= 70) return '#d97706'
  return '#2563eb'
}

async function load() {
  loading.value = true
  try {
    const data = await dashboardApi.global()
    raw.value = data || {}
    error.value = ''
    meta.setAsOf(pick(raw.value, ['as_of', 'asOf', 'server_time', 'generated_at']))
  } catch (err) {
    raw.value = null
    error.value = err && err.message ? `看板数据加载失败：${err.message}` : '看板数据加载失败'
    meta.setAsOf('')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
  const seconds = Math.max(toNumber(meta.refreshSeconds, 300), 30)
  timer = setInterval(load, seconds * 1000)
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.danger-text {
  color: #dc2626;
  font-weight: 600;
}
</style>
