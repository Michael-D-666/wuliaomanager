<template>
  <div class="mm-page">
    <PageHeader title="个人看板" :subtitle="asOfText">
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <!-- 只露 4 格：多出来的卡片叠成牌堆，用两侧按钮切换 -->
    <div v-loading="loading">
      <KpiDeck :cards="kpiCards" @select="onKpi" />
    </div>

    <div class="card">
      <div class="card-title">
        <span>近 30 天借用与归还趋势</span>
        <span class="sub">按库存流水笔数统计</span>
      </div>
      <el-empty
        v-if="!loading && (trendEmpty || !trendRows.length)"
        description="近 30 天还没有借用或归还流水，先去逛一次借料申请"
        :image-size="70"
      >
        <el-button size="small" @click="go('/requests', { scope: 'mine' })">去发起申请</el-button>
      </el-empty>
      <TrendChart
        v-else
        type="line"
        :categories="trendRows.map((r) => r.date)"
        :series="[
          { name: '借用', data: trendRows.map((r) => r.lent) },
          { name: '归还', data: trendRows.map((r) => r.returned) }
        ]"
        :height="260"
        :loading="loading"
      />
    </div>

    <div class="card">
      <div class="card-title">
        <span>在借明细</span>
        <el-link type="primary" :underline="false" @click="go('/borrowings')">查看全部</el-link>
      </div>
      <el-table :data="borrowRows" v-loading="loading" size="small">
        <el-table-column label="单号" width="180">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openRequest(row)">{{ row.doc_no || '—' }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="料号" min-width="140">
          <template #default="{ row }">{{ row.pn || '—' }}</template>
        </el-table-column>
        <el-table-column label="未结清数量" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(row.owed_qty) }}</template>
        </el-table-column>
        <el-table-column label="借出时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.borrowed_at) }}</template>
        </el-table-column>
        <el-table-column label="在借天数" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(row.borrow_days) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="130">
          <template #default="{ row }">{{ row.status_label || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="当前没有在借物料" :image-size="70" />
        </template>
      </el-table>
    </div>

    <div class="card">
      <div class="card-title">
        <span>待处理申请</span>
        <el-link type="primary" :underline="false" @click="go('/requests', { scope: 'mine', status: 'pending' })">查看全部</el-link>
      </div>
      <el-table :data="pendingRows" v-loading="loading" size="small">
        <el-table-column label="单号" width="180">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openRequest(row)">{{ row.doc_no || '—' }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="料号" min-width="140">
          <template #default="{ row }">{{ row.pn || '—' }}</template>
        </el-table-column>
        <el-table-column label="剩余未借" width="100" align="right">
          <template #default="{ row }">{{ fmtInt(row.apply_qty) }}</template>
        </el-table-column>
        <el-table-column label="提交时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.submitted_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="130">
          <template #default="{ row }">{{ row.status_label || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有待处理的申请" :image-size="70" />
        </template>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageHeader from '@/components/PageHeader.vue'
import KpiDeck from '@/components/KpiDeck.vue'
import TrendChart from '@/components/TrendChart.vue'
import { dashboardApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, toNumber, trendSeries } from '@/utils/format'

const router = useRouter()
const meta = useMetaStore()

const raw = ref(null)
const loading = ref(false)
const error = ref('')
let timer = null

const asOfText = computed(() => {
  const value = pick(raw.value || {}, ['as_of'])
  return value ? `数据截至 ${fmtDateTime(value)}` : '点击刷新获取最新数据'
})

const cards = computed(() => {
  const data = raw.value || {}
  const source = data.cards || data
  return {
    pending: toNumber(pick(source, ['pending_count'])),
    notice: toNumber(pick(source, ['notice_pending_count', 'pending_return_count'])),
    borrowed: toNumber(pick(source, ['borrowed_qty'])),
    kinds: toNumber(pick(source, ['material_kinds'])),
    maxDays: toNumber(pick(source, ['max_borrow_days']))
  }
})

// 5 个指标只露 4 格，第 5 张（最长在借天数）叠在第 4 格，用牌堆按钮切换
const kpiCards = computed(() => [
  {
    key: 'pending',
    label: '我的申请待处理',
    value: cards.value.pending,
    unit: '单',
    hint: '等待 PM 确认的申请',
    tone: 'warning',
    clickable: true,
    to: '/requests',
    query: { scope: 'mine', status: 'pending' }
  },
  {
    key: 'notice',
    label: '已报还料待确认',
    value: cards.value.notice,
    unit: '单',
    hint: '等待 PM 确认归还',
    tone: 'warning',
    clickable: true,
    to: '/requests',
    query: { scope: 'mine', status: 'pending_return' }
  },
  {
    key: 'borrowed',
    label: '在借数量',
    value: cards.value.borrowed,
    unit: '件',
    hint: '已借出未归还',
    tone: 'primary',
    clickable: true,
    to: '/borrowings'
  },
  {
    key: 'kinds',
    label: '涉及料号数',
    value: cards.value.kinds,
    unit: '个',
    hint: '在借涉及的料号',
    clickable: true,
    to: '/borrowings'
  },
  {
    key: 'maxdays',
    label: '最长在借天数',
    value: cards.value.maxDays,
    unit: '天',
    hint: '用于跟进长期未归还',
    tone: cards.value.maxDays >= 30 ? 'danger' : ''
  }
])

function onKpi(card) {
  if (card && card.to) go(card.to, card.query)
}
const trendRows = computed(() => {
  const series = trendSeries(pick(raw.value || {}, ['trend', 'trends']))
  return series.dates.map((date, index) => ({
    date,
    lent: series.lent[index],
    returned: series.returned[index]
  }))
})
const borrowRows = computed(() => listOf(raw.value || {}, 'borrowings'))
const pendingRows = computed(() => listOf(raw.value || {}, 'pending'))

// 两条序列全为 0 时画出来只是一片空白，改为带下一步动作的空状态
const trendEmpty = computed(() =>
  trendRows.value.every((r) => !r.lent && !r.returned)
)

function openRequest(row) {
  if (row && row.id) router.push(`/requests/${row.id}`)
}

function go(path, query) {
  router.push({ path, query })
}

function scheduleNext() {
  if (timer) clearInterval(timer)
  const seconds = Math.max(
    toNumber(pick(raw.value || {}, ['refresh_seconds'], meta.refreshSeconds), 300),
    30
  )
  timer = setInterval(load, seconds * 1000)
}

async function load() {
  loading.value = true
  try {
    const data = await dashboardApi.personal()
    raw.value = data || {}
    error.value = ''
    meta.setAsOf(pick(raw.value, ['as_of']))
  } catch (err) {
    raw.value = null
    error.value = err && err.message ? `看板数据加载失败：${err.message}` : '看板数据加载失败'
    meta.setAsOf('')
  } finally {
    loading.value = false
    scheduleNext()
  }
}

onMounted(load)

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>
