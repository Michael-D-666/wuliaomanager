<template>
  <div class="mm-page">
    <PageHeader title="待办中心" subtitle="待我确认借出 / 待我确认归还 / 我已处理">
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <el-tabs v-model="tab" @tab-change="reload">
        <el-tab-pane label="待我确认借出" name="lend" />
        <el-tab-pane label="待我确认归还" name="return" />
        <el-tab-pane label="我已处理" name="processed" />
      </el-tabs>

      <div class="filter-bar">
        <el-select v-model="filters.project_id" placeholder="项目" clearable filterable style="width: 200px" @change="reload">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input
          v-model="filters.keyword"
          placeholder="单号 / 申请人"
          clearable
          style="width: 220px"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column prop="doc_no" label="单号" width="180">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openDetail(row)">{{ row.doc_no || '—' }}</el-link>
          </template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目" min-width="150" show-overflow-tooltip />
        <el-table-column prop="applicant_name" label="申请人" width="100" />
        <el-table-column label="申请数量" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['total_apply_qty', 'open_qty', 'apply_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="已借出" width="90" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['total_lent_qty', 'lent_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="130">
          <template #default="{ row }"><StatusTag :status="row.status" :label="row.status_label" /></template>
        </el-table-column>
        <el-table-column label="提交时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.submitted_at || row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="在借天数" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['borrow_days'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="tab === 'lend'" link type="primary" size="small" @click="openLend(row)">确认借出</el-button>
            <el-button v-if="tab === 'return'" link type="success" size="small" @click="openReturn(row)">确认归还</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty :description="emptyText" :image-size="80" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <LendDialog v-model="lendVisible" :request="active" @submitted="onDone" />
    <ReturnDialog v-model="returnVisible" :request="active" @submitted="onDone" />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import LendDialog from '@/components/LendDialog.vue'
import ReturnDialog from '@/components/ReturnDialog.vue'
import { requestApi, todoApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, totalOf } from '@/utils/format'

const router = useRouter()
const route = useRoute()
const meta = useMetaStore()

const tab = ref('lend')
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const active = ref(null)
const lendVisible = ref(false)
const returnVisible = ref(false)
const filters = reactive({ project_id: null, keyword: '' })

const projectOptions = computed(() => meta.projectOptions)
const emptyText = computed(() => {
  if (tab.value === 'lend') return '没有待确认借出的单据'
  if (tab.value === 'return') return '没有待确认归还的单据'
  return '暂无已处理记录'
})

async function load() {
  loading.value = true
  try {
    const scopeMap = { lend: 'todo_lend', return: 'todo_return', processed: 'processed' }
    const data = await todoApi.list({
      scope: scopeMap[tab.value] || 'todo_lend',
      page: page.value,
      page_size: pageSize.value,
      project_id: filters.project_id || undefined,
      keyword: filters.keyword || undefined
    })
    rows.value = listOf(data)
    total.value = totalOf(data, rows.value.length)
  } catch (err) {
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openDetail(row) {
  router.push(`/requests/${row.id}`)
}

async function fetchDetail(row) {
  try {
    const data = await requestApi.detail(row.id)
    return data && data.request ? data.request : data
  } catch (err) {
    return null
  }
}

async function openLend(row) {
  const detail = await fetchDetail(row)
  if (!detail) return
  active.value = detail
  lendVisible.value = true
}

async function openReturn(row) {
  const detail = await fetchDetail(row)
  if (!detail) return
  active.value = detail
  returnVisible.value = true
}

function onDone() {
  load()
}

onMounted(async () => {
  if (route.query.tab && ['lend', 'return', 'processed'].includes(String(route.query.tab))) {
    tab.value = String(route.query.tab)
  }
  if (route.query.project_id) filters.project_id = Number(route.query.project_id)
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  load()
})
</script>
