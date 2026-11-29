<template>
  <div class="mm-page">
    <PageHeader title="项目看板" :subtitle="asOfText">
      <template #extra>
        <span v-if="projectOptions.length" class="project-pick">
          <span class="project-pick__label">项目</span>
          <el-select
            v-model="projectId"
            class="project-select"
            placeholder="选择项目"
            filterable
            :loading="loading"
            popper-class="project-select__popper"
            @change="onProjectChange"
          >
            <el-option
              v-for="item in projectOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </span>
      </template>
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <!-- 没有可选项目：给一条明确的出路，而不是只留一片空白 -->
    <el-empty v-if="!projectOptions.length && !loading" description="本人暂无可查看的项目">
      <el-button size="small" @click="retryProjects">重新加载项目列表</el-button>
    </el-empty>
    <el-empty v-else-if="!projectId && !loading" description="请先在右上角选择要查看的项目" />

    <template v-if="projectId">
      <div class="grid-cards" v-loading="loading">
        <StatCard label="料号数" :value="stock.kinds" unit="个" hint="本项目库存行数" />
        <StatCard label="账面总量" :value="stock.total" unit="件" hint="total_qty" />
        <StatCard label="可借" :value="stock.available" unit="件" hint="available_qty" tone="success" />
        <StatCard label="在借" :value="stock.borrowed" unit="件" hint="borrowed_qty" tone="primary" />
      </div>

      <div class="grid-cards" v-loading="loading">
        <StatCard
          label="待确认借出"
          :value="todo.pendingLend"
          unit="单"
          hint="点击进入待办中心"
          tone="warning"
          clickable
          @click="goTodo('lend')"
        />
        <StatCard
          label="待确认归还"
          :value="todo.pendingReturn"
          unit="单"
          hint="点击进入待办中心"
          tone="warning"
          clickable
          @click="goTodo('return')"
        />
        <StatCard
          label="超时未确认"
          :value="todo.overdue"
          unit="单"
          :tone="todo.overdue > 0 ? 'danger' : ''"
          hint="提交后超过设定天数仍未处理"
          clickable
          @click="goTodo('lend')"
        />
      </div>

      <div class="grid-2">
        <!-- 在借时长分布：PM 要看的是「料被押了多久」，不是借还笔数 -->
        <div class="card">
          <div class="card-title">
            <span>在借时长分布</span>
            <span class="sub">按在借件数 · 超 {{ hold.longHoldDays }} 天视为长押</span>
          </div>
          <el-empty v-if="!hold.totalQty && !loading" description="当前没有在借物料" :image-size="70" />
          <div v-else class="hold">
            <div v-for="row in hold.buckets" :key="row.label" class="hold__row">
              <span class="hold__label">{{ row.label }}</span>
              <span class="hold__track">
                <span
                  class="hold__fill"
                  :class="`is-${row.tone}`"
                  :style="{ width: barPct(row.qty, hold.totalQty) }"
                />
              </span>
              <span class="hold__qty">{{ fmtInt(row.qty) }} 件</span>
              <span class="hold__req">{{ row.requests ? `${row.requests} 单` : '—' }}</span>
            </div>
            <p class="panel-foot">
              长押 <b>{{ fmtInt(hold.longHoldQty) }}</b> 件 · 占在借 {{ hold.longHoldRatio }}%
            </p>
          </div>
        </div>

        <!-- 料号额度占用：决定「这个料还能不能再借、要不要跟催归还」 -->
        <div class="card">
          <div class="card-title">
            <span>料号额度占用</span>
            <span class="sub">在借 / 清单额度，占用高的排前面</span>
          </div>
          <div class="quota-stats">
            <span><b>{{ fmtInt(quota.totals.fullCount) }}</b> 额度吃满</span>
            <span><b>{{ fmtInt(quota.totals.zeroAvailable) }}</b> 零可借</span>
            <span><b>{{ quota.totals.usageRate }}%</b> 整体占用</span>
          </div>
          <el-empty v-if="!quota.rows.length && !loading" description="本项目还没有库存料号" :image-size="70" />
          <div v-else class="quota">
            <div v-for="row in quota.rows" :key="row.pn" class="quota__row">
              <span class="quota__pn" :title="`${row.pn} ${row.name}`">{{ row.pn }}</span>
              <span class="quota__track">
                <span
                  class="quota__fill"
                  :class="quotaTone(row)"
                  :style="{ width: barPct(row.borrowedQty, row.listQty) }"
                />
              </span>
              <span class="quota__val">{{ fmtInt(row.borrowedQty) }}/{{ fmtInt(row.listQty) }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>在借最久 Top {{ longest.length }}</span>
          <span class="sub">按在借天数倒序，用于跟进长期未归还</span>
        </div>
        <el-table :data="longest" v-loading="loading" size="small">
          <el-table-column label="单号" width="180">
            <template #default="{ row }"><span class="mono">{{ row.doc_no || '—' }}</span></template>
          </el-table-column>
          <el-table-column label="借料人" width="120">
            <template #default="{ row }">{{ row.applicant_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="料号" min-width="150">
            <template #default="{ row }">{{ row.pn || '—' }}</template>
          </el-table-column>
          <el-table-column label="借出时间" width="160">
            <template #default="{ row }">{{ fmtDateTime(row.borrowed_at) }}</template>
          </el-table-column>
          <el-table-column label="在借天数" width="110" align="right">
            <template #default="{ row }">
              <span :class="{ 'danger-text': toNumber(row.days) >= 30 }">{{ fmtInt(row.days) }}</span>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="当前项目没有在借记录" :image-size="70" />
          </template>
        </el-table>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import { dashboardApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, toNumber } from '@/utils/format'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const meta = useMetaStore()

const raw = ref(null)
const loading = ref(false)
const error = ref('')
const projectId = ref(null)
let timer = null

const projectOptions = computed(() => {
  const list = auth.isAdmin ? meta.projects : meta.projects.filter((item) => item.is_pm)
  return list.map((item) => ({ value: item.id, label: item.name || item.code || `项目 ${item.id}` }))
})

const asOfText = computed(() => {
  const value = pick(raw.value || {}, ['as_of'])
  return value ? `数据截至 ${fmtDateTime(value)}` : '点击刷新获取最新数据'
})

const stock = computed(() => {
  const source = (raw.value || {}).inventory || {}
  return {
    kinds: toNumber(pick(source, ['material_kinds'])),
    total: toNumber(pick(source, ['total_qty'])),
    available: toNumber(pick(source, ['available_qty'])),
    borrowed: toNumber(pick(source, ['borrowed_qty']))
  }
})

const todo = computed(() => {
  const source = (raw.value || {}).todo || {}
  return {
    pendingLend: toNumber(pick(source, ['pending_lend'])),
    pendingReturn: toNumber(pick(source, ['pending_return'])),
    overdue: toNumber(pick(source, ['overdue', 'timeout']))
  }
})

const hold = computed(() => {
  const source = pick(raw.value || {}, ['hold']) || {}
  const buckets = Array.isArray(source.buckets) ? source.buckets : []
  return {
    buckets: buckets.map((row) => ({
      label: row.label || '',
      tone: row.tone || 'calm',
      qty: toNumber(row.qty),
      requests: toNumber(row.requests)
    })),
    totalQty: toNumber(source.total_qty),
    longHoldQty: toNumber(source.long_hold_qty),
    longHoldDays: toNumber(source.long_hold_days, 30),
    longHoldRatio: toNumber(source.long_hold_ratio)
  }
})

const quota = computed(() => {
  const source = (raw.value || {}).quota || {}
  const totals = source.totals || {}
  const rows = Array.isArray(source.rows) ? source.rows : []
  return {
    rows: rows.map((row) => ({
      pn: row.pn || '—',
      name: row.name || '',
      unit: row.unit || '',
      listQty: toNumber(row.list_qty),
      borrowedQty: toNumber(row.borrowed_qty),
      availableQty: toNumber(row.available_qty),
      usageRate: row.usage_rate === null || row.usage_rate === undefined ? null : toNumber(row.usage_rate)
    })),
    totals: {
      materials: toNumber(totals.materials),
      fullCount: toNumber(totals.full_count),
      zeroAvailable: toNumber(totals.zero_available),
      usageRate: toNumber(totals.usage_rate)
    }
  }
})

// 条形宽度：非零值给 3% 下限，否则一眼看去像「没有」
function barPct(value, total) {
  const current = toNumber(value)
  const max = toNumber(total)
  if (!max || !current) return '0%'
  const pct = Math.min(Math.max((current * 100) / max, 3), 100)
  return `${pct.toFixed(1)}%`
}

function quotaTone(row) {
  if (!row.borrowedQty) return 'is-muted'
  if (row.listQty > 0 && row.borrowedQty >= row.listQty) return 'is-danger'
  if ((row.usageRate || 0) >= 80) return 'is-warn'
  return 'is-calm'
}

const longest = computed(() => listOf(raw.value || {}, 'longest'))

function goTodo(tab) {
  router.push({ path: '/todos', query: { tab, project_id: projectId.value } })
}

function scheduleNext() {
  if (timer) clearInterval(timer)
  const seconds = Math.max(
    toNumber(pick(raw.value || {}, ['refresh_seconds'], meta.refreshSeconds), 300),
    30
  )
  timer = setInterval(load, seconds * 1000)
}

// 切换项目：写回地址栏 + 记住选择，然后重新拉数据。
// 旧数字不清空（清空会闪一下 0，像是真的没数据），由加载遮罩表明正在换项目。
const REMEMBER_KEY = 'mm_project_id'

function onProjectChange(value) {
  if (!value) return
  localStorage.setItem(REMEMBER_KEY, String(value))
  // 写回地址栏：刷新、复制链接都停在这个项目上
  if (Number(route.query.project_id) !== Number(value)) {
    router.replace({ query: { ...route.query, project_id: value } }).catch(() => {})
  }
  load()
}

// 请求序号：快速连点项目时，只认最后一次的结果，避免先发后到把画面覆盖回旧项目
let reqSeq = 0

async function load() {
  if (!projectId.value) return
  const seq = ++reqSeq
  loading.value = true
  try {
    const data = await dashboardApi.project(projectId.value)
    if (seq !== reqSeq) return
    raw.value = data || {}
    error.value = ''
    meta.setAsOf(pick(raw.value, ['as_of']))
  } catch (err) {
    if (seq !== reqSeq) return
    raw.value = null
    error.value = err && err.message ? `看板数据加载失败：${err.message}` : '看板数据加载失败'
    meta.setAsOf('')
  } finally {
    if (seq === reqSeq) {
      loading.value = false
      scheduleNext()
    }
  }
}

async function ensureProjects() {
  if (meta.projects.length) return
  try {
    await meta.ensure(true)
  } catch (err) {
    /* 页面显示空状态，用户可点「重新加载」再试 */
  }
}

async function retryProjects() {
  try {
    await meta.ensure(true)
  } catch (err) {
    /* 仍然失败就维持空状态 */
  }
  pickInitialProject()
  if (projectId.value) load()
}

function pickInitialProject() {
  const allowed = (id) => projectOptions.value.some((item) => item.value === id)
  const fromQuery = route.query.project_id ? Number(route.query.project_id) : null
  const fromStore = Number(localStorage.getItem(REMEMBER_KEY) || 0) || null
  projectId.value = allowed(fromQuery)
    ? fromQuery
    : allowed(fromStore)
      ? fromStore
      : projectOptions.value[0]?.value || null
}

onMounted(async () => {
  await ensureProjects()
  pickInitialProject()
  if (projectId.value) {
    localStorage.setItem(REMEMBER_KEY, String(projectId.value))
    if (Number(route.query.project_id) !== Number(projectId.value)) {
      router.replace({ query: { ...route.query, project_id: projectId.value } }).catch(() => {})
    }
    load()
  }
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
/* 项目切换器：加一个「项目」小标签，别让它看起来像搜索框 */
.project-pick {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.project-pick__label {
  font-size: 12px;
  color: var(--mm-text-muted);
  white-space: nowrap;
}

.project-select {
  width: 220px;
}

@media (max-width: 760px) {
  .project-pick {
    width: 100%;
  }

  .project-select {
    width: 100%;
  }
}

.danger-text {
  color: #dc2626;
  font-weight: 600;
}

/* ---- 在借时长分布 ---- */
.hold {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 2px;
}

.hold__row {
  display: grid;
  grid-template-columns: 74px 1fr 56px 44px;
  align-items: center;
  gap: 10px;
}

.hold__label {
  font-size: 12px;
  color: var(--mm-text-secondary);
  white-space: nowrap;
}

.hold__track,
.quota__track {
  position: relative;
  height: 8px;
  border-radius: 4px;
  background: color-mix(in oklab, var(--mm-ink) 8%, transparent);
  overflow: hidden;
}

.hold__fill,
.quota__fill {
  display: block;
  height: 100%;
  border-radius: 4px;
  transition: width 520ms var(--mm-ease);
}

.hold__fill.is-ok { background: var(--mm-success); }
.hold__fill.is-calm { background: var(--mm-mist); }
.hold__fill.is-warn { background: var(--mm-warning); }
.hold__fill.is-danger { background: var(--mm-danger); }

.quota__fill.is-calm { background: var(--mm-signal); }
.quota__fill.is-warn { background: var(--mm-warning); }
.quota__fill.is-danger { background: var(--mm-danger); }
.quota__fill.is-muted { background: color-mix(in oklab, var(--mm-ink) 18%, transparent); }

.hold__qty {
  font-size: 13px;
  font-weight: 600;
  color: var(--mm-ink);
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.hold__req {
  font-size: 11px;
  color: var(--mm-text-muted);
  text-align: right;
}

.panel-foot {
  margin: 4px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--mm-border);
  font-size: 12px;
  color: var(--mm-text-secondary);
}

.panel-foot b {
  color: var(--mm-ink);
  font-variant-numeric: tabular-nums;
}

/* ---- 料号额度占用 ---- */
.quota-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--mm-text-muted);
}

.quota-stats b {
  margin-right: 3px;
  font-size: 15px;
  color: var(--mm-ink);
  font-variant-numeric: tabular-nums;
}

.quota {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.quota__row {
  display: grid;
  grid-template-columns: 118px 1fr 62px;
  align-items: center;
  gap: 10px;
}

.quota__pn {
  font-size: 12px;
  color: var(--mm-text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.quota__val {
  font-size: 12px;
  color: var(--mm-ink);
  text-align: right;
  font-variant-numeric: tabular-nums;
}

@media (max-width: 760px) {
  .hold__row { grid-template-columns: 66px 1fr 50px 0; }
  .hold__req { display: none; }
  .quota__row { grid-template-columns: 92px 1fr 56px; }
}
</style>
