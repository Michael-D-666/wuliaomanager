<template>
  <div class="mm-page">
    <PageHeader title="库存流水" subtitle="流水只增不改，任一笔变动均可回溯单据与操作人">
      <template #actions>
        <el-button @click="onExport">导出</el-button>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-select v-model="filters.project_id" placeholder="项目" clearable filterable style="width: 180px" @change="reload">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select
          v-model="filters.material_id"
          placeholder="料号"
          clearable
          filterable
          remote
          :remote-method="searchMaterials"
          style="width: 200px"
          @change="reload"
        >
          <el-option v-for="item in materialOptions" :key="item.id" :label="`${item.pn} · ${item.name || ''}`" :value="item.id" />
        </el-select>
        <el-select v-model="filters.txn_type" placeholder="变动类型" clearable style="width: 130px" @change="reload">
          <el-option v-for="item in txnTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="filters.doc_no" placeholder="单号" clearable style="width: 170px" @keyup.enter="reload" @clear="reload" />
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          value-format="YYYY-MM-DD"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          style="width: 240px"
          @change="reload"
        />
        <el-button type="primary" @click="reload">查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column label="时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="doc_no" label="单号" width="175">
          <template #default="{ row }"><span class="mono">{{ row.doc_no || '—' }}</span></template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目" min-width="140" show-overflow-tooltip />
        <el-table-column prop="pn" label="料号" width="140" />
        <el-table-column label="SN" width="150">
          <template #default="{ row }"><span class="mono">{{ row.sn || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <StatusTag :status="row.txn_type" :label="row.txn_type_label" />
          </template>
        </el-table-column>
        <el-table-column label="数量" width="80" align="right">
          <template #default="{ row }">{{ fmtInt(row.qty) }}</template>
        </el-table-column>
        <el-table-column label="总量 前→后" width="110" align="center">
          <template #default="{ row }">
            <span class="muted">{{ fmtInt(row.before_total) }}</span> → <b>{{ fmtInt(row.after_total) }}</b>
          </template>
        </el-table-column>
        <el-table-column label="可借 前→后" width="110" align="center">
          <template #default="{ row }">
            <span class="muted">{{ fmtInt(row.before_available) }}</span> → <b>{{ fmtInt(row.after_available) }}</b>
          </template>
        </el-table-column>
        <el-table-column label="在借 前→后" width="110" align="center">
          <template #default="{ row }">
            <span class="muted">{{ fmtInt(row.before_borrowed) }}</span> → <b>{{ fmtInt(row.after_borrowed) }}</b>
          </template>
        </el-table-column>
        <el-table-column label="操作人" width="105">
          <template #default="{ row }">{{ row.operator_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.remark || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有符合条件的流水" :image-size="80" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { materialApi, txnApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, totalOf } from '@/utils/format'

const meta = useMetaStore()

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const materialOptions = ref([])
const dateRange = ref(null)
const filters = reactive({ project_id: null, material_id: null, txn_type: '', doc_no: '' })

const projectOptions = computed(() => meta.projectOptions)
const txnTypeOptions = computed(() => meta.txnTypes)

async function searchMaterials(keyword) {
  try {
    const data = await materialApi.list({ keyword: keyword || undefined, page: 1, page_size: 50 })
    materialOptions.value = listOf(data)
  } catch (err) {
    materialOptions.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const data = await txnApi.list({
      project_id: filters.project_id || undefined,
      material_id: filters.material_id || undefined,
      txn_type: filters.txn_type || undefined,
      doc_no: filters.doc_no || undefined,
      date_from: dateRange.value && dateRange.value[0] ? dateRange.value[0] : undefined,
      date_to: dateRange.value && dateRange.value[1] ? dateRange.value[1] : undefined,
      page: page.value,
      page_size: pageSize.value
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

function reset() {
  filters.project_id = null
  filters.material_id = null
  filters.txn_type = ''
  filters.doc_no = ''
  dateRange.value = null
  reload()
}

function onExport() {
  ElMessage.info('CSV 导出请在报表中心使用导出按钮（携带登录凭证下载）')
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  searchMaterials('')
  load()
})
</script>
