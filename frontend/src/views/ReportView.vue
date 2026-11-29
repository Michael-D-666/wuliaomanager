<template>
  <div class="mm-page">
    <PageHeader title="报表中心" subtitle="报表口径与看板一致，CSV 导出携带登录凭证直接下载">
      <template #extra>
        <el-select v-model="projectId" placeholder="全部可见项目" clearable filterable style="width: 210px" @change="loadCurrent">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
      </template>
      <template #actions>
        <el-button @click="loadCurrent" :loading="loading">刷新</el-button>
        <el-button type="primary" :loading="exporting" @click="exportCurrent">导出当前报表</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <el-tabs v-model="tab" @tab-change="onTabChange">
        <el-tab-pane label="在借未还明细" name="borrow-detail">
          <el-table :data="detailRows" v-loading="loading" size="small" max-height="560">
            <el-table-column label="单号" width="175">
              <template #default="{ row }"><span class="mono">{{ row.doc_no || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="借料人" width="105">
              <template #default="{ row }">{{ row.applicant_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="部门" width="120" show-overflow-tooltip>
              <template #default="{ row }">{{ row.dept_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="项目" min-width="140" show-overflow-tooltip>
              <template #default="{ row }">{{ row.project_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="料号" width="140">
              <template #default="{ row }">{{ row.pn || '—' }}</template>
            </el-table-column>
            <el-table-column label="名称" min-width="130" show-overflow-tooltip>
              <template #default="{ row }">{{ row.name || '—' }}</template>
            </el-table-column>
            <el-table-column label="在借数量" width="100" align="right">
              <template #default="{ row }">{{ fmtInt(row.qty) }}</template>
            </el-table-column>
            <el-table-column label="借出时间" width="155">
              <template #default="{ row }">{{ fmtDateTime(row.borrowed_at) }}</template>
            </el-table-column>
            <el-table-column label="在借天数" width="100" align="right">
              <template #default="{ row }">
                <b :class="{ 'danger-text': toNumber(row.days) >= 30 }">{{ fmtInt(row.days) }}</b>
              </template>
            </el-table-column>
            <el-table-column label="经办 PM" width="105">
              <template #default="{ row }">{{ row.pm_name || '—' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="当前没有在借未还记录" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="在借时长排行" name="aging">
          <div class="filter-bar">
            <el-radio-group v-model="agingBy" @change="loadAging">
              <el-radio-button value="person">按人</el-radio-button>
              <el-radio-button value="material">按料号</el-radio-button>
            </el-radio-group>
            <span class="muted" style="font-size: 12px">按最长在借天数倒序，用于跟进长期未归还物料</span>
          </div>
          <el-table :data="agingRows" v-loading="loading" size="small" style="margin-top: 12px" max-height="520">
            <el-table-column type="index" label="#" width="50" />
            <el-table-column v-if="agingBy === 'person'" label="借料人" min-width="140">
              <template #default="{ row }">{{ row.name || '—' }}</template>
            </el-table-column>
            <el-table-column v-if="agingBy === 'person'" label="部门" width="140">
              <template #default="{ row }">{{ row.dept_name || '—' }}</template>
            </el-table-column>
            <el-table-column v-if="agingBy === 'material'" label="料号" width="160">
              <template #default="{ row }">{{ row.pn || '—' }}</template>
            </el-table-column>
            <el-table-column v-if="agingBy === 'material'" label="物料名称" min-width="160">
              <template #default="{ row }">{{ row.name || '—' }}</template>
            </el-table-column>
            <el-table-column label="在借数量" width="110" align="right">
              <template #default="{ row }">{{ fmtInt(row.qty) }}</template>
            </el-table-column>
            <el-table-column label="最长在借天数" width="130" align="right">
              <template #default="{ row }">
                <b :class="{ 'danger-text': toNumber(row.max_days) >= 30 }">{{ fmtInt(row.max_days) }}</b>
              </template>
            </el-table-column>
            <el-table-column label="涉及单据数" width="120" align="right">
              <template #default="{ row }">{{ fmtInt(row.doc_count) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无排行数据" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="库存汇总" name="summary">
          <el-table :data="summaryRows" v-loading="loading" size="small" max-height="520">
            <el-table-column label="料号" width="160">
              <template #default="{ row }">{{ row.pn || '—' }}</template>
            </el-table-column>
            <el-table-column label="物料名称" min-width="160" show-overflow-tooltip>
              <template #default="{ row }">{{ row.name || '—' }}</template>
            </el-table-column>
            <el-table-column label="清单数量" width="105" align="right">
              <template #default="{ row }">{{ fmtInt(row.list_qty) }}</template>
            </el-table-column>
            <el-table-column label="账面总量" width="105" align="right">
              <template #default="{ row }">{{ fmtInt(row.total_qty) }}</template>
            </el-table-column>
            <el-table-column label="可借" width="90" align="right">
              <template #default="{ row }">{{ fmtInt(row.available_qty) }}</template>
            </el-table-column>
            <el-table-column label="在借" width="90" align="right">
              <template #default="{ row }">{{ fmtInt(row.borrowed_qty) }}</template>
            </el-table-column>
            <el-table-column label="占用率" width="170">
              <template #default="{ row }">
                <el-progress
                  :percentage="rowRate(row)"
                  :stroke-width="8"
                  :color="rowRate(row) >= 90 ? '#dc2626' : rowRate(row) >= 70 ? '#d97706' : '#2563eb'"
                />
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无汇总数据" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { downloadReport, reportApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, toNumber } from '@/utils/format'

const meta = useMetaStore()

const tab = ref('borrow-detail')
const projectId = ref(null)
const loading = ref(false)
const exporting = ref(false)
const agingBy = ref('person')
const detailRows = ref([])
const agingRows = ref([])
const summaryRows = ref([])

const projectOptions = computed(() => meta.projectOptions)

function baseParams() {
  return { project_id: projectId.value || undefined }
}

function rowRate(row) {
  const list = toNumber(row.list_qty)
  const borrowed = toNumber(row.borrowed_qty)
  if (!list) return 0
  return Math.min(Math.round((borrowed * 100) / list), 100)
}

async function loadDetail() {
  loading.value = true
  try {
    const data = await reportApi.borrowDetail(baseParams())
    detailRows.value = listOf(data)
  } catch (err) {
    detailRows.value = []
  } finally {
    loading.value = false
  }
}

async function loadAging() {
  loading.value = true
  try {
    const data = await reportApi.aging({ ...baseParams(), by: agingBy.value })
    agingRows.value = listOf(data)
  } catch (err) {
    agingRows.value = []
  } finally {
    loading.value = false
  }
}

async function loadSummary() {
  loading.value = true
  try {
    const data = await reportApi.summary(baseParams())
    summaryRows.value = listOf(data, 'stock')
  } catch (err) {
    summaryRows.value = []
  } finally {
    loading.value = false
  }
}

function loadCurrent() {
  if (tab.value === 'borrow-detail') loadDetail()
  else if (tab.value === 'aging') loadAging()
  else loadSummary()
}

function onTabChange() {
  loadCurrent()
}

async function exportCurrent() {
  exporting.value = true
  try {
    const params = { ...baseParams() }
    if (tab.value === 'aging') params.by = agingBy.value
    const name = await downloadReport(tab.value, params)
    ElMessage.success(`已开始下载 ${name}`)
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  loadDetail()
})
</script>

<style scoped>
.danger-text {
  color: #dc2626;
}
</style>
