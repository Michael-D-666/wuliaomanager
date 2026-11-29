<template>
  <div class="mm-page" v-loading="loading">
    <PageHeader :title="detail ? `单据 ${detail.doc_no || ''}` : '单据详情'" :subtitle="detail ? detail.project_name : ''">
      <template #actions>
        <el-button @click="$router.back()">返回</el-button>
        <el-button @click="load">刷新</el-button>
        <el-button v-if="canCancel" type="danger" plain @click="cancel">撤回</el-button>
        <el-button v-if="canNotice" @click="openNotice">还料告知</el-button>
        <el-button v-if="canLend" type="primary" @click="openLend">确认借出</el-button>
        <el-button v-if="canReject" type="danger" @click="reject">拒绝</el-button>
        <el-button v-if="canReturn" type="success" @click="openReturn">确认归还</el-button>
      </template>
    </PageHeader>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <el-empty v-if="!detail && !loading" description="单据不存在或无权查看" />

    <template v-if="detail">
      <div class="card">
        <div class="card-title"><span>单据信息</span></div>
        <el-descriptions :column="3" border size="small">
          <el-descriptions-item label="单号"><span class="mono">{{ detail.doc_no || '—' }}</span></el-descriptions-item>
          <el-descriptions-item label="项目">{{ detail.project_name || '—' }}</el-descriptions-item>
          <el-descriptions-item label="申请人">
            {{ detail.applicant_name || '—' }}
            <span v-if="detail.applicant_dept" class="muted">（{{ detail.applicant_dept }}）</span>
          </el-descriptions-item>
          <el-descriptions-item label="状态">
            <StatusTag :status="detail.status" :label="detail.status_label" />
          </el-descriptions-item>
          <el-descriptions-item label="提交时间">{{ fmtDateTime(detail.submitted_at) }}</el-descriptions-item>
          <el-descriptions-item label="处理时间">{{ fmtDateTime(detail.processed_at) }}</el-descriptions-item>
          <el-descriptions-item label="处理人">{{ detail.processor_name || '—' }}</el-descriptions-item>
          <el-descriptions-item label="在借天数">{{ fmtInt(detail.borrow_days) }}</el-descriptions-item>
          <el-descriptions-item label="提醒次数">{{ fmtInt(detail.remind_count) }}</el-descriptions-item>
          <el-descriptions-item label="用途" :span="3">{{ detail.purpose || '—' }}</el-descriptions-item>
          <el-descriptions-item v-if="detail.reject_reason" label="拒绝理由" :span="3">
            <span class="danger-text">{{ detail.reject_reason }}</span>
          </el-descriptions-item>
          <el-descriptions-item v-if="detail.remark" label="备注" :span="3">{{ detail.remark }}</el-descriptions-item>
        </el-descriptions>
      </div>

      <div class="card">
        <div class="card-title">
          <span>申请明细</span>
          <span class="sub">申请 / 借出 / 已告知 / 已归还 / 未结清</span>
        </div>
        <el-table :data="items" size="small">
          <el-table-column prop="pn" label="料号" width="150" />
          <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
          <el-table-column prop="spec" label="规格" min-width="130" show-overflow-tooltip />
          <el-table-column label="SN" width="60">
            <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
          </el-table-column>
          <el-table-column label="申请" width="70" align="right">
            <template #default="{ row }">{{ fmtInt(row.apply_qty) }}</template>
          </el-table-column>
          <el-table-column label="借出" width="70" align="right">
            <template #default="{ row }">{{ fmtInt(row.lent_qty) }}</template>
          </el-table-column>
          <el-table-column label="已告知" width="80" align="right">
            <template #default="{ row }">{{ fmtInt(row.notice_qty) }}</template>
          </el-table-column>
          <el-table-column label="已归还" width="80" align="right">
            <template #default="{ row }">{{ fmtInt(row.returned_qty) }}</template>
          </el-table-column>
          <el-table-column label="未结清" width="80" align="right">
            <template #default="{ row }">
              <span :class="{ 'danger-text': toNumber(row.owed_qty) > 0 }">{{ fmtInt(row.owed_qty) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="SN 列表" min-width="180">
            <template #default="{ row }">
              <div v-if="snList(row.sns).length" class="tag-list">
                <el-tag v-for="sn in snList(row.sns)" :key="sn" size="small" type="info">{{ sn }}</el-tag>
              </div>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无明细" :image-size="70" />
          </template>
        </el-table>
      </div>

      <div class="card">
        <div class="card-title"><span>归还记录</span></div>
        <el-table :data="returnRecords" size="small">
          <el-table-column prop="doc_no" label="归还单号" width="180" />
          <el-table-column label="归还明细" min-width="280">
            <template #default="{ row }">
              <span v-if="recordLines(row).length">{{ recordLines(row).join('，') }}</span>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="操作人" width="100">
            <template #default="{ row }">{{ row.operator_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="时间" width="150">
            <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无归还记录" :image-size="70" />
          </template>
        </el-table>
      </div>

      <div class="card">
        <div class="card-title"><span>操作日志</span></div>
        <el-empty v-if="!logs.length" description="暂无操作日志" :image-size="70" />
        <el-timeline v-else>
          <el-timeline-item
            v-for="(log, index) in logs"
            :key="log.id || index"
            :timestamp="fmtDateTime(log.created_at || log.time)"
            placement="top"
          >
            <div class="log-line">
              <b>{{ log.action_label || log.action || '操作' }}</b>
              <span class="muted"> · {{ log.user_name || log.operator_name || '系统' }}</span>
            </div>
            <div v-if="log.detail || log.remark" class="muted" style="font-size: 12px">
              {{ log.detail || log.remark }}
            </div>
          </el-timeline-item>
        </el-timeline>
      </div>
    </template>

    <LendDialog v-model="lendVisible" :request="detail" @submitted="onActionDone" />
    <ReturnDialog v-model="returnVisible" :request="detail" @submitted="onActionDone" />
    <ReturnNoticeDialog v-model="noticeVisible" :request="detail" @submitted="onActionDone" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import LendDialog from '@/components/LendDialog.vue'
import ReturnDialog from '@/components/ReturnDialog.vue'
import ReturnNoticeDialog from '@/components/ReturnNoticeDialog.vue'
import { requestApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { fmtDateTime, fmtInt, listOf, pick, snList, toNumber } from '@/utils/format'

const route = useRoute()
const auth = useAuthStore()

const detail = ref(null)
const loading = ref(false)
const error = ref('')
const lendVisible = ref(false)
const returnVisible = ref(false)
const noticeVisible = ref(false)

const items = computed(() => (detail.value && detail.value.items) || [])
const openQty = computed(() =>
  items.value.reduce((sum, item) => sum + Math.max(toNumber(item.apply_qty) - toNumber(item.lent_qty), 0), 0)
)
const owedQty = computed(() => items.value.reduce((sum, item) => sum + toNumber(item.owed_qty), 0))
const isApplicant = computed(
  () => detail.value && auth.user && toNumber(detail.value.applicant_id) === toNumber(auth.user.id)
)
const isPmSide = computed(() => auth.isPm)

const canCancel = computed(
  () =>
    detail.value &&
    isApplicant.value &&
    detail.value.status === 'pending' &&
    toNumber(pick(detail.value, ['total_lent_qty'], 0)) === 0
)
const canNotice = computed(
  () =>
    detail.value &&
    isApplicant.value &&
    owedQty.value > 0 &&
    ['lent', 'partial_lent', 'partial_returned'].includes(detail.value.status)
)
const canLend = computed(
  () => detail.value && isPmSide.value && ['pending', 'partial_lent'].includes(detail.value.status) && openQty.value > 0
)
const canReject = computed(
  () => detail.value && isPmSide.value && ['pending', 'partial_lent'].includes(detail.value.status)
)
const canReturn = computed(
  () =>
    detail.value &&
    isPmSide.value &&
    owedQty.value > 0 &&
    ['lent', 'partial_lent', 'pending_return', 'partial_returned'].includes(detail.value.status)
)

const returnRecords = computed(() => {
  const data = detail.value || {}
  const list = data.returns || data.return_records || data.acceptances || []
  return Array.isArray(list) ? list : listOf(list)
})


// 归还记录里的明细：后端给 items[]（pn/qty/sns），只展示「料号 × 数量」
function recordLines(row) {
  const list = Array.isArray(row && row.items) ? row.items : []
  return list
    .filter((item) => toNumber(item.qty) > 0)
    .map((item) => `${item.pn || '—'} × ${toNumber(item.qty)}`)
}
const logs = computed(() => {
  const data = detail.value || {}
  const list = data.logs || data.operation_logs || data.timeline || []
  return Array.isArray(list) ? list : listOf(list)
})

async function load() {
  loading.value = true
  try {
    const data = await requestApi.detail(route.params.id)
    detail.value = data && data.request ? data.request : data
    error.value = ''
  } catch (err) {
    detail.value = null
    error.value = err && err.message ? `单据加载失败：${err.message}` : '单据加载失败'
  } finally {
    loading.value = false
  }
}

function onActionDone() {
  load()
}

async function cancel() {
  try {
    await ElMessageBox.confirm('确认撤回该申请单？撤回后需重新发起申请。', '撤回申请', {
      type: 'warning',
      confirmButtonText: '撤回',
      cancelButtonText: '取消'
    })
  } catch (err) {
    return
  }
  try {
    await requestApi.cancel(detail.value.id)
    ElMessage.success('已撤回')
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function reject() {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('请填写拒绝理由（必填）', '拒绝申请', {
      confirmButtonText: '确认拒绝',
      cancelButtonText: '取消',
      inputType: 'textarea',
      inputPlaceholder: '例如：可用数量不足，请调整数量后重新申请',
      inputValidator: (value) => (value && value.trim() ? true : '拒绝理由不能为空')
    })
    reason = result.value
  } catch (err) {
    return
  }
  try {
    await ElMessageBox.confirm('确认拒绝该申请？库存不会发生变化。', '确认拒绝', { type: 'warning' })
  } catch (err) {
    return
  }
  try {
    await requestApi.reject(detail.value.id, { reason: reason.trim(), reject_reason: reason.trim() })
    ElMessage.success('已拒绝')
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

function openLend() {
  lendVisible.value = true
}
function openReturn() {
  returnVisible.value = true
}
function openNotice() {
  noticeVisible.value = true
}

watch(() => route.params.id, load)
onMounted(load)
</script>

<style scoped>
.danger-text {
  color: #dc2626;
  font-weight: 600;
}
.log-line {
  font-size: 13px;
}
</style>
