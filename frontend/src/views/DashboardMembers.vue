<template>
  <div class="mm-page">
    <PageHeader title="项目成员看板" :subtitle="asOfText">
      <template #extra>
        <el-select
          v-model="projectId"
          placeholder="选择项目"
          filterable
          style="width: 220px"
          :loading="loading"
          @change="onProjectChange"
        >
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
      </template>
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <el-empty
      v-if="!projectOptions.length && !loading"
      description="本人暂无可管理项目，项目成员看板仅对项目 PM 与管理员开放"
    />
    <el-empty v-else-if="!projectId && !loading" description="请选择要查看的项目" />

    <template v-if="projectId">
      <!-- 只露 4 格：多的卡片叠成牌堆，按钮切换 -->
      <div v-loading="loading">
        <KpiDeck :cards="kpiCards" />
      </div>

      <div class="card">
        <div class="card-title">
          <span>成员借料概况</span>
          <span class="sub">
            共 {{ members.length }} 人，{{ filtered.length }} 人符合筛选项；点成员行查看全部记录
          </span>
        </div>

        <div class="filter-bar">
          <el-input
            v-model="keyword"
            placeholder="搜索姓名 / 账号 / 部门"
            clearable
            style="width: 240px"
            :prefix-icon="Search"
          />
          <el-switch v-model="onlyBorrowing" active-text="只看有在借的成员" />
          <span class="spacer"></span>
          <el-tag v-if="totals.pendingCount > 0" type="warning" effect="plain">
            {{ totals.pendingCount }} 笔申请待确认
          </el-tag>
        </div>

        <el-table
          :data="filtered"
          v-loading="loading"
          size="small"
          row-key="user_id"
          class="member-table"
          :default-sort="{ prop: 'borrowed_qty', order: 'descending' }"
          style="margin-top: 12px"
          @row-click="openMember"
        >
          <el-table-column label="成员" min-width="180">
            <template #default="{ row }">
              <div class="who">
                <span class="who-name">{{ row.name || row.username }}</span>
                <span class="who-sub mono">{{ row.username }}</span>
                <el-icon class="who-go"><ArrowRight /></el-icon>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="部门" width="120">
            <template #default="{ row }">{{ row.dept_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="角色" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.is_pm ? 'warning' : 'info'" effect="plain">
                {{ row.is_pm ? '项目 PM' : '成员' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="在借件数" prop="borrowed_qty" width="110" align="right" sortable>
            <template #default="{ row }">
              <strong>{{ fmtInt(row.borrowed_qty) }}</strong>
            </template>
          </el-table-column>
          <el-table-column label="涉及料号" prop="material_kinds" width="110" align="right" sortable>
            <template #default="{ row }">{{ fmtInt(row.material_kinds) }}</template>
          </el-table-column>
          <el-table-column label="最长在借" prop="max_borrow_days" width="110" align="right" sortable>
            <template #default="{ row }">
              <span :class="{ 'is-long': toNumber(row.max_borrow_days) >= totals.longHoldDays }">
                {{ fmtInt(row.max_borrow_days) }} 天
              </span>
            </template>
          </el-table-column>
          <el-table-column label="长押单" prop="long_hold_count" width="100" align="right" sortable>
            <template #default="{ row }">
              <el-tag v-if="toNumber(row.long_hold_count) > 0" size="small" type="danger" effect="plain">
                {{ fmtInt(row.long_hold_count) }}
              </el-tag>
              <span v-else class="muted">0</span>
            </template>
          </el-table-column>
          <el-table-column label="待确认申请" prop="pending_count" width="110" align="right" sortable>
            <template #default="{ row }">{{ fmtInt(row.pending_count) }}</template>
          </el-table-column>
          <el-table-column label="最近借出" width="150">
            <template #default="{ row }">
              <span class="muted">{{ row.last_borrowed_at ? fmtDateTime(row.last_borrowed_at) : '—' }}</span>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty
              :image-size="70"
              :description="onlyBorrowing ? '没有成员有在借物料，关掉筛选看全部成员' : '该项目还没有成员，去项目管理里添加'"
            />
          </template>
        </el-table>
      </div>

      <div class="card">
        <div class="card-title">
          <span>全员在借时长分布</span>
          <span class="sub">按成员的最长在借天数，横条长度 = 天数</span>
        </div>
        <div v-if="!members.length" class="muted">暂无成员数据</div>
        <div v-else class="bars">
          <div v-for="row in holdBars" :key="row.user_id" class="bar-row">
            <span class="bar-name">{{ row.name || row.username }}</span>
            <span class="bar-track">
              <span
                class="bar-fill"
                :class="{ 'is-long': row.max_borrow_days >= totals.longHoldDays }"
                :style="{ width: row.pct + '%' }"
              ></span>
            </span>
            <span class="bar-value">{{ row.max_borrow_days }} 天</span>
          </div>
        </div>
      </div>
    </template>

    <!-- 成员子页面：悬浮抽屉，装这个人的全部记录 -->
    <el-drawer
      v-model="drawerVisible"
      :size="drawerSize"
      :with-header="false"
      append-to-body
      class="member-drawer"
      @closed="onDrawerClosed"
    >
      <div v-if="active" class="md">
        <header class="md__head">
          <span class="md__avatar" aria-hidden="true">{{ (active.name || '?').slice(0, 1) }}</span>
          <div class="md__who">
            <h3>
              {{ active.name || active.username }}
              <span class="md__account mono">{{ active.username }}</span>
            </h3>
            <p>{{ active.dept_name || '—' }} · {{ active.is_pm ? '项目 PM' : '项目成员' }}</p>
          </div>
          <button type="button" class="md__close" aria-label="关闭成员面板" @click="drawerVisible = false">
            <el-icon><Close /></el-icon>
          </button>
        </header>

        <ul class="md__stats">
          <li>
            <span>在借件数</span>
            <b>{{ fmtInt(active.borrowed_qty) }}</b>
          </li>
          <li>
            <span>涉及料号</span>
            <b>{{ fmtInt(active.material_kinds) }}</b>
          </li>
          <li>
            <span>最长在借</span>
            <b :class="{ 'is-long': toNumber(active.max_borrow_days) >= totals.longHoldDays }">
              {{ fmtInt(active.max_borrow_days) }} 天
            </b>
          </li>
          <li>
            <span>待确认申请</span>
            <b>{{ fmtInt(active.pending_count) }}</b>
          </li>
        </ul>

        <section class="md__block">
          <div class="md__blockhead">
            <h4>当前在借</h4>
            <span>{{ activeItems.length }} 笔 · 合计 {{ fmtInt(sumQty(activeItems)) }} 件</span>
          </div>
          <ul v-if="activeItems.length" class="md__list">
            <li
              v-for="item in activeItems"
              :key="item.doc_no"
              class="md__row"
              role="button"
              tabindex="0"
              @click="openRequest(item)"
              @keydown.enter="openRequest(item)"
            >
              <span class="md__doc mono">{{ item.doc_no }}</span>
              <span class="md__pn mono">{{ item.pn || '—' }}</span>
              <span class="md__num">{{ fmtInt(item.owed_qty) }} 件</span>
              <span class="md__num" :class="{ 'is-long': toNumber(item.days) >= totals.longHoldDays }">
                {{ fmtInt(item.days) }} 天
              </span>
              <span class="md__state">
                <i class="md__dot" :class="{ 'is-long': toNumber(item.days) >= totals.longHoldDays }"></i>
                {{ item.status_label || '—' }}
              </span>
            </li>
          </ul>
          <p v-else class="md__empty">当前没有在借物料。</p>
        </section>

        <section class="md__block">
          <div class="md__blockhead">
            <h4>全部记录</h4>
            <span>
              共 {{ fmtInt(recordsTotal) }} 条<template v-if="recordsTotal > records.length"
                >，已显示 {{ records.length }}</template
              >
            </span>
          </div>

          <div v-loading="recordsLoading" class="md__records">
            <ul v-if="records.length" class="md__list">
              <li
                v-for="rec in records"
                :key="rec.id"
                class="md__row md__row--record"
                role="button"
                tabindex="0"
                @click="openRecord(rec)"
                @keydown.enter="openRecord(rec)"
              >
                <span class="md__doc mono">{{ pick(rec, ['doc_no']) || '—' }}</span>
                <span class="md__purpose">{{ pick(rec, ['purpose']) || '未填用途' }}</span>
                <span class="md__time">{{ fmtDateTime(pick(rec, ['submitted_at', 'created_at'])) }}</span>
                <span class="md__state md__state--plain">{{ statusLabel(rec) }}</span>
              </li>
            </ul>
            <p v-else-if="!recordsLoading" class="md__empty">还没有提交过借料申请。</p>
            <div v-if="recordsTotal > records.length" class="md__more">
              <el-button size="small" :loading="recordsLoading" @click="loadMoreRecords">
                再加载 {{ recordsPageSize }} 条
              </el-button>
            </div>
          </div>
        </section>

        <footer class="md__foot">
          <span class="muted">点任意一行打开完整单据</span>
          <el-button size="small" @click="drawerVisible = false">关闭</el-button>
        </footer>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Close, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import KpiDeck from '@/components/KpiDeck.vue'
import { dashboardApi, requestApi } from '@/api'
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
const keyword = ref('')
const onlyBorrowing = ref(true)
let timer = null

/* ---- 成员子页面（抽屉）---- */
const drawerVisible = ref(false)
const active = ref(null)
const records = ref([])
const recordsTotal = ref(0)
const recordsPage = ref(1)
const recordsPageSize = 30
const recordsLoading = ref(false)
let reqSeq = 0

const projectOptions = computed(() => {
  const list = auth.isAdmin ? meta.projects : meta.projects.filter((item) => item.is_pm)
  return list.map((item) => ({ value: item.id, label: item.name || item.code || `项目 ${item.id}` }))
})

const asOfText = computed(() => {
  const value = pick(raw.value || {}, ['as_of'])
  return value ? `数据截至 ${fmtDateTime(value)}` : '点击刷新获取最新数据'
})

const members = computed(() => listOf(raw.value || {}, 'members'))

const totals = computed(() => {
  const source = (raw.value || {}).member_totals || {}
  return {
    members: toNumber(pick(source, ['members'])),
    borrowingMembers: toNumber(pick(source, ['borrowing_members'])),
    borrowedQty: toNumber(pick(source, ['borrowed_qty'])),
    kinds: toNumber(pick(source, ['material_kinds'])),
    longHoldMembers: toNumber(pick(source, ['long_hold_members'])),
    pendingCount: toNumber(pick(source, ['pending_count'])),
    longHoldDays: toNumber(pick(source, ['long_hold_days'], 30), 30)
  }
})

// 5 个指标只露 4 格：第 5 张叠在第 4 格，用牌堆按钮切换
const kpiCards = computed(() => [
  { key: 'members', label: '项目成员', value: totals.value.members, unit: '人', hint: '含 PM 与成员' },
  {
    key: 'borrowing',
    label: '有物料在手的成员',
    value: totals.value.borrowingMembers,
    unit: '人',
    hint: '在借件数 > 0',
    tone: 'primary'
  },
  { key: 'qty', label: '在借件数', value: totals.value.borrowedQty, unit: '件', hint: '本项目未结清合计' },
  { key: 'kinds', label: '涉及料号', value: totals.value.kinds, unit: '个', hint: '在借涉及的不同料号' },
  {
    key: 'longhold',
    label: '长押成员',
    value: totals.value.longHoldMembers,
    unit: '人',
    tone: totals.value.longHoldMembers > 0 ? 'danger' : '',
    hint: `有在借超 ${totals.value.longHoldDays} 天的单据`
  }
])

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return members.value.filter((row) => {
    if (onlyBorrowing.value && !toNumber(row.borrowed_qty)) return false
    if (!kw) return true
    return [row.name, row.username, row.dept_name]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(kw))
  })
})

// 横条按「长押阈值」归一：按最大值归一会让 2 天的条也撑满，视觉上夸大风险
const holdBars = computed(() => {
  const threshold = totals.value.longHoldDays || 30
  return members.value
    .filter((row) => toNumber(row.max_borrow_days) > 0)
    .sort((a, b) => toNumber(b.max_borrow_days) - toNumber(a.max_borrow_days))
    .map((row) => {
      const days = toNumber(row.max_borrow_days)
      return {
        ...row,
        max_borrow_days: days,
        pct: Math.min(100, Math.max(2, Math.round((days / threshold) * 100)))
      }
    })
})

const activeItems = computed(() => (active.value && active.value.items) || [])

const drawerSize = computed(() => (typeof window !== 'undefined' && window.innerWidth <= 760 ? '100%' : 620))

function sumQty(items) {
  return (items || []).reduce((sum, item) => sum + toNumber(item.owed_qty), 0)
}

function statusLabel(rec) {
  return pick(rec, ['status_label', 'status_label_name', 'status']) || '—'
}

function openRequest(item) {
  if (item && item.id) {
    drawerVisible.value = false
    router.push(`/requests/${item.id}`)
  }
}

function openRecord(rec) {
  if (rec && rec.id) {
    drawerVisible.value = false
    router.push(`/requests/${rec.id}`)
  }
}

async function loadRecords(reset = true) {
  if (!active.value || !projectId.value) return
  if (reset) {
    records.value = []
    recordsTotal.value = 0
    recordsPage.value = 1
  }
  recordsLoading.value = true
  try {
    const data = await requestApi.list({
      scope: 'project',
      project_id: projectId.value,
      applicant_id: active.value.user_id,
      page: recordsPage.value,
      page_size: recordsPageSize
    })
    const rows = listOf(data, 'items')
    records.value = reset ? rows : records.value.concat(rows)
    recordsTotal.value = toNumber(pick(data, ['total'], records.value.length), records.value.length)
  } catch (err) {
    if (reset) records.value = []
  } finally {
    recordsLoading.value = false
  }
}

function loadMoreRecords() {
  recordsPage.value += 1
  loadRecords(false)
}

function openMember(row) {
  if (!row) return
  active.value = row
  drawerVisible.value = true
  loadRecords(true)
}

function onDrawerClosed() {
  records.value = []
  recordsTotal.value = 0
  recordsPage.value = 1
}

function scheduleNext() {
  if (timer) clearInterval(timer)
  const seconds = Math.max(toNumber(pick(raw.value || {}, ['refresh_seconds'], meta.refreshSeconds), 300), 30)
  timer = setInterval(load, seconds * 1000)
}

async function load() {
  if (!projectId.value) return
  // 请求序号：连点项目时只认最后一次，避免先发后到覆盖成旧项目的数据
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
    error.value = err && err.message ? `成员数据加载失败：${err.message}` : '成员数据加载失败'
    meta.setAsOf('')
  } finally {
    if (seq === reqSeq) {
      loading.value = false
      scheduleNext()
    }
  }
}

// 切项目：不清空旧数据（清空会闪 0），由加载遮罩 + 选择器 spinner 表明正在切换
function onProjectChange(value) {
  if (!value) return
  load()
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 空状态兜底 */
    }
  }
  const queryProject = route.query.project_id ? Number(route.query.project_id) : null
  const allowed = projectOptions.value.some((item) => item.value === queryProject)
  projectId.value = allowed ? queryProject : projectOptions.value[0]?.value || null
  load()
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.who {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.who-name {
  font-weight: 600;
}

.who-sub {
  color: var(--mm-text-muted);
  font-size: 11px;
}

.who-go {
  margin-left: 2px;
  color: var(--mm-text-muted);
  opacity: 0;
  transform: translateX(-3px);
  transition: opacity var(--mm-dur) var(--mm-ease), transform var(--mm-dur) var(--mm-ease);
}

.member-table :deep(.el-table__row) {
  cursor: pointer;
}

.member-table :deep(.el-table__row:hover) .who-go {
  opacity: 1;
  transform: none;
}

.is-long {
  color: var(--mm-danger);
  font-weight: 600;
}

.bars {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.bar-row {
  display: grid;
  grid-template-columns: 140px 1fr 72px;
  align-items: center;
  gap: 12px;
  font-size: 13px;
}

.bar-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bar-track {
  height: 8px;
  border-radius: 4px;
  background: color-mix(in oklab, var(--mm-ink) 10%, transparent);
  overflow: hidden;
}

.bar-fill {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--mm-signal);
  transform-origin: left center;
  animation: mm-grow 640ms var(--mm-ease) both;
}

.bar-fill.is-long {
  background: var(--mm-danger);
}

.bar-value {
  text-align: right;
  color: var(--mm-text-secondary);
  font-variant-numeric: tabular-nums;
}

/* ---------- 成员子页面（抽屉） ---------- */
.md {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 4px 2px 8px;
}

.md__head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--mm-border);
}

.md__avatar {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border-radius: var(--mm-radius-sm);
  background: var(--mm-ink);
  color: var(--mm-bg);
  font-size: 16px;
  font-weight: 700;
}

.md__who {
  min-width: 0;
  flex: 1 1 auto;
}

.md__who h3 {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--mm-ink);
  letter-spacing: 0;
}

.md__account {
  font-size: 11px;
  font-weight: 400;
  color: var(--mm-text-muted);
}

.md__who p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--mm-text-secondary);
}

.md__close {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--mm-radius-sm);
  background: transparent;
  color: var(--mm-text-secondary);
  cursor: pointer;
  transition: background var(--mm-dur) var(--mm-ease), color var(--mm-dur) var(--mm-ease);
}

.md__close:hover {
  background: color-mix(in oklab, var(--mm-signal) 12%, transparent);
  color: var(--mm-signal);
}

.md__close:focus-visible {
  outline: 2px solid var(--mm-signal);
  outline-offset: 1px;
}

.md__stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1px;
  margin: 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--mm-border);
  border-radius: var(--mm-radius-sm);
  overflow: hidden;
  background: var(--mm-border);
}

.md__stats li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  background: var(--mm-glass-strong);
}

.md__stats span {
  font-size: 11px;
  color: var(--mm-text-muted);
}

.md__stats b {
  font-size: 18px;
  font-weight: 700;
  color: var(--mm-ink);
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.01em;
}

.md__stats b.is-long {
  color: var(--mm-danger);
}

.md__block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.md__blockhead {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.md__blockhead h4 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--mm-ink);
}

.md__blockhead span {
  font-size: 11px;
  color: var(--mm-text-muted);
  font-variant-numeric: tabular-nums;
}

.md__list {
  margin: 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--mm-border);
  border-radius: var(--mm-radius-sm);
  overflow: hidden;
  background: color-mix(in oklab, var(--mm-ice) 45%, transparent);
}

.md__row {
  display: grid;
  grid-template-columns: 150px minmax(90px, 1fr) 68px 56px minmax(84px, auto);
  align-items: center;
  gap: 8px;
  min-height: 38px;
  padding: 0 12px;
  font-size: 12.5px;
  border-top: 1px solid color-mix(in oklab, var(--mm-ink) 6%, transparent);
  cursor: pointer;
  transition: background var(--mm-dur) var(--mm-ease);
}

.md__row:first-child {
  border-top: 0;
}

.md__row:hover {
  background: color-mix(in oklab, var(--mm-signal) 8%, transparent);
}

.md__row:focus-visible {
  outline: 2px solid var(--mm-signal);
  outline-offset: -2px;
}

.md__row--record {
  grid-template-columns: 150px minmax(90px, 1fr) 132px minmax(80px, auto);
}

.md__doc {
  color: var(--mm-signal);
  font-size: 12px;
  border-bottom: 1px solid transparent;
}

.md__row:hover .md__doc {
  border-bottom-color: currentColor;
}

.md__pn,
.md__purpose {
  color: var(--mm-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.md__num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  color: var(--mm-text-secondary);
}

.md__num.is-long {
  color: var(--mm-danger);
  font-weight: 600;
}

.md__state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  justify-content: flex-end;
  color: var(--mm-text-secondary);
  white-space: nowrap;
}

.md__state--plain {
  font-size: 12px;
}

.md__dot {
  width: 5px;
  height: 5px;
  border-radius: 999px;
  background: currentColor;
  opacity: 0.7;
}

.md__dot.is-long {
  background: var(--mm-danger);
  opacity: 1;
}

.md__time {
  color: var(--mm-text-muted);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.md__empty {
  margin: 0;
  padding: 16px 12px;
  border: 1px dashed var(--mm-border);
  border-radius: var(--mm-radius-sm);
  font-size: 12.5px;
  color: var(--mm-text-muted);
  text-align: center;
}

.md__records {
  min-height: 60px;
}

.md__more {
  display: flex;
  justify-content: center;
  padding-top: 10px;
}

.md__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid var(--mm-border);
  font-size: 11px;
}

@media (max-width: 760px) {
  .bar-row {
    grid-template-columns: 88px 1fr 60px;
  }

  .md__stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .md__row,
  .md__row--record {
    grid-template-columns: 1fr auto;
    row-gap: 2px;
    padding: 8px 12px;
  }

  .md__pn,
  .md__purpose,
  .md__time {
    grid-column: 1 / -1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .bar-fill {
    animation: none;
  }

  .member-table :deep(.el-table__row:hover) .who-go {
    transition: none;
  }
}
</style>