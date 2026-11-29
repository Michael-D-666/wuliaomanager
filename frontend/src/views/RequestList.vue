<template>
  <div class="mm-page">
    <PageHeader title="借料申请" subtitle="我的申请与项目内申请单">
      <template #actions>
        <el-button type="primary" @click="$router.push('/requests/new')">新建申请</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <el-tabs v-model="scope" @tab-change="onScopeChange">
        <el-tab-pane label="我的申请" name="mine" />
        <el-tab-pane v-if="auth.isPm" label="本项目全部" name="project" />
      </el-tabs>

      <div class="filter-bar">
        <el-select
          v-if="scope === 'project'"
          v-model="filters.project_id"
          placeholder="项目"
          clearable
          filterable
          style="width: 200px"
          @change="reload"
        >
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="filters.status" placeholder="状态" clearable style="width: 160px" @change="reload">
          <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input
          v-model="filters.keyword"
          placeholder="单号 / 申请人 / 料号"
          clearable
          style="width: 220px"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-button type="primary" @click="reload">查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" class="request-table" style="margin-top: 12px">
        <el-table-column prop="doc_no" label="单号" width="148">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openDetail(row)">{{ row.doc_no || '—' }}</el-link>
          </template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目" min-width="108" show-overflow-tooltip />
        <el-table-column v-if="scope === 'project'" prop="applicant_name" label="申请人" width="88" />
        <el-table-column label="申请数量" width="78" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['total_apply_qty', 'apply_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="已借出" width="78" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['total_lent_qty', 'lent_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="已归还" width="78" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['total_returned_qty', 'returned_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="132" class-name="col-status">
          <template #default="{ row }"><StatusTag :status="row.status" :label="row.status_label" /></template>
        </el-table-column>
        <el-table-column label="提交时间" width="136">
          <template #default="{ row }">{{ fmtDateTime(row.submitted_at || row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="在借天数" width="76" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['borrow_days'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="128" fixed="right" class-name="col-actions">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
              <el-button
                v-if="canCancel(row)"
                link
                type="danger"
                size="small"
                @click="cancel(row)"
              >
                撤回
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有符合条件的申请单" :image-size="80" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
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
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { requestApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, toNumber, totalOf } from '@/utils/format'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const meta = useMetaStore()

const scope = ref('mine')
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const filters = reactive({ project_id: null, status: '', keyword: '' })

const statusOptions = computed(() => meta.statuses)
const projectOptions = computed(() => meta.projectOptions)

function canCancel(row) {
  const lent = toNumber(pick(row, ['total_lent_qty', 'lent_qty'], 0))
  return row.status === 'pending' && lent === 0
}

async function load() {
  loading.value = true
  try {
    const params = {
      scope: scope.value,
      page: page.value,
      page_size: pageSize.value,
      status: filters.status || undefined,
      keyword: filters.keyword || undefined,
      project_id: filters.project_id || undefined
    }
    const data = await requestApi.list(params)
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
  filters.status = ''
  filters.keyword = ''
  reload()
}

function onScopeChange() {
  reload()
}

function openDetail(row) {
  router.push(`/requests/${row.id}`)
}

async function cancel(row) {
  try {
    await ElMessageBox.confirm(`确认撤回申请单 ${row.doc_no}？撤回后需重新发起申请。`, '撤回申请', {
      type: 'warning',
      confirmButtonText: '撤回',
      cancelButtonText: '取消'
    })
  } catch (err) {
    return
  }
  try {
    await requestApi.cancel(row.id)
    ElMessage.success('已撤回')
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

onMounted(async () => {
  const query = route.query
  if (query.scope === 'project' && auth.isPm) scope.value = 'project'
  if (query.status) filters.status = String(query.status)
  if (query.project_id) filters.project_id = Number(query.project_id)
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  if (scope.value === 'project' && !filters.project_id && meta.projects.length) {
    filters.project_id = meta.projects[0].id
  }
  load()
})
</script>

<style scoped>
/* 操作列：按钮不换行、不被表格右边缘裁掉。
   el-button 默认给相邻按钮 12px 外边距，两枚小号文字按钮会撑出列宽，
   显得挤到左边状态列上；这里统一收成 2px 并靠右对齐。 */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 2px;
  white-space: nowrap;
}

.row-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.row-actions :deep(.el-button) {
  padding: 0 2px;
}

/* 状态列：标签不折行、不撑破列宽 */
.request-table :deep(.col-status .cell) {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 操作列紧贴表格右边缘，留一点呼吸 */
.request-table :deep(.col-actions .cell) {
  padding-right: 8px;
  padding-left: 8px;
}
</style>
