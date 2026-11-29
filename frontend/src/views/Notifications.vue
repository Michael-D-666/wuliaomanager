<template>
  <div class="mm-page">
    <PageHeader title="消息通知" subtitle="站内消息列表，可标记已读">
      <template #actions>
        <el-switch v-model="unreadOnly" active-text="只看未读" @change="reload" />
        <el-button :disabled="!unreadTotal" @click="markAll">全部已读</el-button>
        <el-button @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <div class="card" v-loading="loading">
      <el-empty v-if="!rows.length && !loading" description="暂无消息" />
      <div v-for="item in rows" :key="item.id" class="msg" :class="{ unread: !item.is_read }">
        <div class="msg-head">
          <div class="msg-title">
            <el-tag v-if="!item.is_read" size="small" type="warning">未读</el-tag>
            <span>{{ item.title }}</span>
          </div>
          <span class="muted">{{ fmtDateTime(item.created_at) }}</span>
        </div>
        <div class="msg-content">{{ item.content || '—' }}</div>
        <div class="msg-actions">
          <el-link v-if="item.link" type="primary" :underline="false" @click="openLink(item)">查看单据</el-link>
          <el-link v-if="!item.is_read" type="primary" :underline="false" @click="markRead(item)">标记已读</el-link>
        </div>
      </div>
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
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { notificationApi } from '@/api'
import { fmtDateTime, listOf, totalOf } from '@/utils/format'

const router = useRouter()
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const unreadOnly = ref(false)
const loading = ref(false)
const unreadTotal = ref(0)

async function load() {
  loading.value = true
  try {
    const data = await notificationApi.list({
      unread_only: unreadOnly.value ? 1 : 0,
      page: page.value,
      page_size: pageSize.value
    })
    rows.value = listOf(data)
    total.value = totalOf(data, rows.value.length)
    try {
      unreadTotal.value = await notificationApi.unreadCount()
    } catch (err) {
      unreadTotal.value = 0
    }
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

async function markRead(item) {
  try {
    await notificationApi.markRead(item.id)
    item.is_read = true
    ElMessage.success('已标记为已读')
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function markAll() {
  try {
    await notificationApi.markAllRead()
    ElMessage.success('已全部标记为已读')
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

function openLink(item) {
  if (item.link) router.push(item.link)
}

onMounted(load)
</script>

<style scoped>
.msg {
  padding: 12px 10px;
  border-bottom: 1px solid var(--mm-border);
}
.msg.unread {
  background: var(--mm-primary-soft);
  border-radius: 6px;
}
.msg-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: center;
}
.msg-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
}
.msg-content {
  font-size: 12.5px;
  color: var(--mm-text-sub);
  margin: 6px 0;
  white-space: pre-wrap;
}
.msg-actions {
  display: flex;
  gap: 14px;
}
</style>
