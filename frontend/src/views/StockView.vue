<template>
  <div class="mm-page">
    <PageHeader title="库存查询" subtitle="项目库存与序列号台账">
      <template #actions>
        <el-button @click="onExport">导出</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <el-tabs v-model="tab" @tab-change="onTabChange">
        <el-tab-pane label="库存表" name="stock">
          <div class="filter-bar">
            <el-select v-model="stockFilters.project_id" placeholder="项目" clearable filterable style="width: 190px" @change="reloadStock">
              <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-input v-model="stockFilters.keyword" placeholder="料号 / 名称" clearable style="width: 200px" @keyup.enter="reloadStock" @clear="reloadStock" />
            <el-input v-model="stockFilters.category" placeholder="类别" clearable style="width: 150px" @keyup.enter="reloadStock" @clear="reloadStock" />
            <el-button type="primary" @click="reloadStock">查询</el-button>
            <el-button @click="resetStock">重置</el-button>
            <span class="spacer"></span>
            <span class="muted" style="font-size: 12px">导出请使用报表中心，或按筛选条件联系管理员</span>
          </div>
          <el-table :data="stockPageRows" v-loading="stockLoading" size="small" style="margin-top: 12px">
            <el-table-column prop="project_name" label="项目" min-width="150" show-overflow-tooltip />
            <el-table-column prop="pn" label="料号" width="140" />
            <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
            <el-table-column prop="category" label="类别" width="100" show-overflow-tooltip />
            <el-table-column prop="spec" label="规格" min-width="120" show-overflow-tooltip />
            <el-table-column prop="unit" label="单位" width="64" />
            <el-table-column label="SN" width="62">
              <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column label="清单数量" width="95" align="right">
              <template #default="{ row }">{{ fmtInt(row.list_qty) }}</template>
            </el-table-column>
            <el-table-column label="账面总量" width="95" align="right">
              <template #default="{ row }">{{ fmtInt(row.total_qty) }}</template>
            </el-table-column>
            <el-table-column label="可借" width="80" align="right">
              <template #default="{ row }">{{ fmtInt(row.available_qty) }}</template>
            </el-table-column>
            <el-table-column label="在借" width="80" align="right">
              <template #default="{ row }">{{ fmtInt(row.borrowed_qty) }}</template>
            </el-table-column>
            <el-table-column label="剩余额度" width="95" align="right">
              <template #default="{ row }">{{ fmtInt(pick(row, ['remain_list_qty'], Math.max(toNumber(row.list_qty) - toNumber(row.borrowed_qty), 0))) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="没有符合条件的库存记录" :image-size="80" />
            </template>
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="stockPage"
              v-model:page-size="stockPageSize"
              :total="stockRows.length"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadStock"
              @size-change="reloadStock"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="SN 台账" name="sn">
          <div class="filter-bar">
            <el-select v-model="snFilters.project_id" placeholder="项目" clearable filterable style="width: 190px" @change="reloadSn">
              <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-select v-model="snFilters.status" placeholder="状态" clearable style="width: 140px" @change="reloadSn">
              <el-option v-for="item in snStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-input v-model="snFilters.keyword" placeholder="SN / 料号 / 借用人" clearable style="width: 220px" @keyup.enter="reloadSn" @clear="reloadSn" />
            <el-button type="primary" @click="reloadSn">查询</el-button>
          </div>
          <el-table :data="snRows" v-loading="snLoading" size="small" style="margin-top: 12px">
            <el-table-column prop="sn" label="SN" width="170">
              <template #default="{ row }"><span class="mono">{{ row.sn || '—' }}</span></template>
            </el-table-column>
            <el-table-column prop="pn" label="料号" width="140" />
            <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
            <el-table-column label="状态" width="100">
              <template #default="{ row }"><StatusTag :status="row.status" :label="row.status_label" /></template>
            </el-table-column>
            <el-table-column label="借用人" width="110">
              <template #default="{ row }">{{ row.holder_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="关联单据" width="170">
              <template #default="{ row }">
                <span class="mono">{{ row.doc_no || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="note" label="备注" min-width="150" show-overflow-tooltip>
              <template #default="{ row }">{{ row.note || '—' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="没有符合条件的序列号" :image-size="80" />
            </template>
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="snPage"
              v-model:page-size="snPageSize"
              :total="snTotal"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadSn"
              @size-change="reloadSn"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { snApi, stockApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtInt, listOf, pick, toNumber, totalOf } from '@/utils/format'

const meta = useMetaStore()

const tab = ref('stock')
const stockAllRows = ref([])
const stockPage = ref(1)
const stockPageSize = ref(20)
const stockLoading = ref(false)
const stockRows = computed(() => stockAllRows.value)
const stockPageRows = computed(() => {
  const start = (stockPage.value - 1) * stockPageSize.value
  return stockAllRows.value.slice(start, start + stockPageSize.value)
})
const stockFilters = reactive({ project_id: null, keyword: '', category: '' })

const snRows = ref([])
const snTotal = ref(0)
const snPage = ref(1)
const snPageSize = ref(20)
const snLoading = ref(false)
const snFilters = reactive({ project_id: null, status: '', keyword: '' })

const projectOptions = computed(() => meta.projectOptions)
const snStatusOptions = computed(() => meta.snStatuses)

async function loadStock() {
  stockLoading.value = true
  try {
    const data = await stockApi.list({
      project_id: stockFilters.project_id || undefined,
      keyword: stockFilters.keyword || undefined,
      category: stockFilters.category || undefined,
      page: stockPage.value,
      page_size: stockPageSize.value
    })
    stockAllRows.value = listOf(data)
  } catch (err) {
    stockAllRows.value = []
  } finally {
    stockLoading.value = false
  }
}

function reloadStock() {
  stockPage.value = 1
  loadStock()
}

function resetStock() {
  stockFilters.project_id = null
  stockFilters.keyword = ''
  stockFilters.category = ''
  reloadStock()
}

async function loadSn() {
  snLoading.value = true
  try {
    const data = await snApi.list({
      project_id: snFilters.project_id || undefined,
      status: snFilters.status || undefined,
      keyword: snFilters.keyword || undefined,
      page: snPage.value,
      page_size: snPageSize.value
    })
    snRows.value = listOf(data)
    snTotal.value = totalOf(data, snRows.value.length)
  } catch (err) {
    snRows.value = []
    snTotal.value = 0
  } finally {
    snLoading.value = false
  }
}

function reloadSn() {
  snPage.value = 1
  loadSn()
}

function onTabChange(name) {
  if (name === 'sn' && !snRows.value.length) loadSn()
  if (name === 'stock' && !stockRows.value.length) loadStock()
}

function onExport() {
  ElMessage.info('导出功能在报表中心统一提供（CSV 下载），本页仅支持筛选查看')
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  await loadStock()
})
</script>
