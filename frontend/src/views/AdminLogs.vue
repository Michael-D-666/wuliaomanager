<template>
  <div class="mm-page">
    <PageHeader title="操作日志" subtitle="只可查询，不可修改或删除">
      <template #actions>
        <el-button @click="load" :loading="loading">刷新</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-input v-model="filters.action" placeholder="动作，如 登录 / 确认借出" clearable style="width: 200px" @keyup.enter="reload" @clear="reload" />
        <el-input v-model="filters.user_id" placeholder="操作人 ID" clearable style="width: 150px" @keyup.enter="reload" @clear="reload" />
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
        <el-table-column label="时间" width="155">
          <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作人" width="120">
          <template #default="{ row }">{{ row.user_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="动作" width="150">
          <template #default="{ row }"><span class="mono">{{ row.action || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="对象类型" width="120">
          <template #default="{ row }">{{ row.target_type || '—' }}</template>
        </el-table-column>
        <el-table-column label="对象" width="150">
          <template #default="{ row }"><span class="mono">{{ row.target_id || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="详情" min-width="260" show-overflow-tooltip>
          <template #default="{ row }">{{ row.detail || '—' }}</template>
        </el-table-column>
        <el-table-column label="IP" width="130">
          <template #default="{ row }">{{ row.ip || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有符合条件的日志" :image-size="80" />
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
import { onMounted, reactive, ref } from 'vue'
import PageHeader from '@/components/PageHeader.vue'
import { adminApi } from '@/api'
import { fmtDateTime, listOf, totalOf } from '@/utils/format'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const dateRange = ref(null)
const filters = reactive({ action: '', user_id: '' })

async function load() {
  loading.value = true
  try {
    const data = await adminApi.logs({
      action: filters.action || undefined,
      user_id: filters.user_id || undefined,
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
  filters.action = ''
  filters.user_id = ''
  dateRange.value = null
  reload()
}

onMounted(load)
</script>

