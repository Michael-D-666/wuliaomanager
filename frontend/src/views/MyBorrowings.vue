<template>
  <div class="mm-page">
    <PageHeader title="我的借用" subtitle="本人当前在借明细，可勾选归还数量与 SN 提交还料告知">
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <el-table :data="rows" v-loading="loading" size="small">
        <el-table-column label="单号" width="180">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openDetail(row)">{{ row.doc_no || '—' }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="项目" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.project_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="料号" width="150">
          <template #default="{ row }">{{ row.pn || '—' }}</template>
        </el-table-column>
        <el-table-column label="名称" min-width="130" show-overflow-tooltip>
          <template #default="{ row }">{{ row.name || '—' }}</template>
        </el-table-column>
        <el-table-column label="未结清数量" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(row.owed_qty) }}</template>
        </el-table-column>
        <el-table-column label="SN" min-width="200">
          <template #default="{ row }">
            <div v-if="snList(row.sns).length" class="tag-list">
              <el-tag v-for="sn in snList(row.sns)" :key="sn" size="small" type="info">{{ sn }}</el-tag>
            </div>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="借出时间" width="155">
          <template #default="{ row }">{{ fmtDateTime(row.borrowed_at) }}</template>
        </el-table-column>
        <el-table-column label="在借天数" width="100" align="right">
          <template #default="{ row }">
            <span :class="{ 'danger-text': toNumber(row.borrow_days) >= 30 }">{{ fmtInt(row.borrow_days) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="提醒次数" width="100" align="right">
          <template #default="{ row }">{{ fmtInt(row.remind_count) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="130">
          <template #default="{ row }"><StatusTag :status="row.status" :label="row.status_label" /></template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.can_notice !== false" link type="primary" size="small" @click="openNotice(row)">
              还料告知
            </el-button>
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="当前没有在借物料" :image-size="80" />
        </template>
      </el-table>
    </div>

    <ReturnNoticeDialog v-model="noticeVisible" :request="active" @submitted="onNotified" />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import ReturnNoticeDialog from '@/components/ReturnNoticeDialog.vue'
import { myApi, requestApi } from '@/api'
import { fmtDateTime, fmtInt, listOf, snList, toNumber } from '@/utils/format'

const router = useRouter()

const rows = ref([])
const loading = ref(false)
const active = ref(null)
const noticeVisible = ref(false)

async function load() {
  loading.value = true
  try {
    const data = await myApi.borrowings()
    rows.value = listOf(data)
  } catch (err) {
    rows.value = []
  } finally {
    loading.value = false
  }
}

function openDetail(row) {
  if (row && row.id) router.push(`/requests/${row.id}`)
}

async function openNotice(row) {
  try {
    const data = await requestApi.detail(row.id)
    active.value = data && data.request ? data.request : data
    noticeVisible.value = true
  } catch (err) {
    /* 拦截器提示 */
  }
}

function onNotified() {
  load()
}

onMounted(load)
</script>

<style scoped>
.danger-text {
  color: #dc2626;
  font-weight: 600;
}
</style>
