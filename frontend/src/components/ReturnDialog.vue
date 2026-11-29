<template>
  <el-dialog
    :model-value="modelValue"
    title="确认归还"
    width="940px"
    top="6vh"
    :close-on-click-modal="false"
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="onOpen"
  >
    <div v-if="request" class="req-head">
      <span>单号 <b class="mono">{{ request.doc_no || '—' }}</b></span>
      <span>项目 {{ request.project_name || '—' }}</span>
      <span>借料人 {{ request.applicant_name || '—' }}</span>
    </div>

    <el-table :data="rows" size="small" v-loading="loading" max-height="340">
      <el-table-column prop="pn" label="料号" width="140" />
      <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
      <el-table-column label="SN" width="62">
        <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
      </el-table-column>
      <el-table-column prop="lent_qty" label="借出" width="60" align="right" />
      <el-table-column prop="returned_qty" label="已归还" width="72" align="right" />
      <el-table-column prop="owed_qty" label="未结清" width="72" align="right" />
      <el-table-column label="本次归还" width="128">
        <template #default="{ row }">
          <el-input-number v-model="row.qty" :min="0" :max="row.owed_qty" size="small" controls-position="right" style="width: 100%" />
        </template>
      </el-table-column>
      <el-table-column label="归还 SN" min-width="230">
        <template #default="{ row }">
          <SnPicker v-if="row.sn_managed" v-model="row.sns" :options="row.snOptions" placeholder="选择归还 SN" />
          <span v-else class="muted">按数量归还</span>
        </template>
      </el-table-column>
    </el-table>

    <template #footer>
      <span class="footer-total muted">本次归还 {{ totalQty }} 件</span>
      <el-button @click="close">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">确认归还</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { requestApi } from '@/api'
import { idempotencyKey, pick, snList, toNumber } from '@/utils/format'
import SnPicker from './SnPicker.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  request: { type: Object, default: null },
  noticeMode: { type: Boolean, default: false }
})
const emit = defineEmits(['update:modelValue', 'submitted'])

const loading = ref(false)
const submitting = ref(false)
const rows = ref([])
const totalQty = computed(() => rows.value.reduce((sum, row) => sum + toNumber(row.qty), 0))

function buildRows(detail) {
  const items = (detail && detail.items) || []
  return items.map((item) => {
    const owed = pick(item, ['owed_qty', 'unsettled_qty'], Math.max(toNumber(item.lent_qty) - toNumber(item.returned_qty), 0))
    const borrowedSns = snList(item.sns)
    return {
      item_id: item.id,
      material_id: item.material_id,
      pn: item.pn,
      name: item.name,
      sn_managed: Boolean(item.sn_managed),
      lent_qty: toNumber(item.lent_qty),
      returned_qty: toNumber(item.returned_qty),
      owed_qty: toNumber(owed),
      qty: toNumber(owed),
      sns: [],
      snOptions: borrowedSns.map((sn) => ({ sn, status: 'borrowed', hint: '借出中' }))
    }
  })
}

function onOpen() {
  rows.value = buildRows(props.request)
}

function close() {
  emit('update:modelValue', false)
}

async function submit() {
  const payloadRows = rows.value.filter((row) => toNumber(row.qty) > 0)
  if (!payloadRows.length) {
    ElMessage.warning('请填写本次归还数量')
    return
  }
  for (const row of payloadRows) {
    if (row.sn_managed && row.sns.length !== toNumber(row.qty)) {
      ElMessage.warning(`${row.pn} 需选择与归还数量一致的 SN（当前 ${row.sns.length}/${row.qty}）`)
      return
    }
  }
  try {
    await ElMessageBox.confirm(
      `确认归还 ${totalQty.value} 件？归还后恢复可借数量。`,
      '确认归还',
      { type: 'warning', confirmButtonText: '确认归还', cancelButtonText: '取消' }
    )
  } catch (err) {
    return
  }
  submitting.value = true
  try {
    const payload = {
      idempotency_key: idempotencyKey(),
      items: payloadRows.map((row) => ({
        item_id: row.item_id,
        material_id: row.material_id,
        qty: toNumber(row.qty),
        sns: row.sn_managed ? row.sns : []
      }))
    }
    const result = await requestApi.confirmReturn(props.request.id, payload)
    ElMessage.success('已确认归还')
    emit('submitted', result, payload)
    close()
  } catch (err) {
    /* 拦截器已提示 */
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.req-head {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
  font-size: 12.5px;
  margin-bottom: 12px;
}

.footer-total {
  margin-right: 14px;
  font-size: 12px;
}
</style>
