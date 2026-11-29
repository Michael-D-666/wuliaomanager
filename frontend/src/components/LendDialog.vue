<template>
  <el-dialog
    :model-value="modelValue"
    title="确认借出"
    width="920px"
    top="6vh"
    :close-on-click-modal="false"
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="onOpen"
  >
    <div v-if="request" class="req-head">
      <span>单号 <b class="mono">{{ request.doc_no || '—' }}</b></span>
      <span>项目 {{ request.project_name || '—' }}</span>
      <span>申请人 {{ request.applicant_name || '—' }}</span>
      <span class="muted">可修改本次借出数量（部分借出），序列号物料需逐片选择 SN</span>
    </div>

    <el-table :data="rows" size="small" v-loading="loading" max-height="420">
      <el-table-column prop="pn" label="料号" width="140" />
      <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
      <el-table-column label="SN" width="62">
        <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
      </el-table-column>
      <el-table-column prop="apply_qty" label="申请" width="60" align="right" />
      <el-table-column prop="lent_qty" label="已借" width="60" align="right" />
      <el-table-column prop="owed_qty" label="剩余未借" width="82" align="right" />
      <el-table-column label="本次借出" width="128">
        <template #default="{ row }">
          <el-input-number v-model="row.qty" :min="0" :max="row.owed_qty" size="small" controls-position="right" style="width: 100%" />
        </template>
      </el-table-column>
      <el-table-column label="选择 SN" min-width="230">
        <template #default="{ row }">
          <SnPicker v-if="row.sn_managed" v-model="row.sns" :options="snOptions(row)" placeholder="选择在库 SN" />
          <span v-else class="muted">按数量借出</span>
        </template>
      </el-table-column>
    </el-table>

    <el-alert
      v-if="snWarning"
      :title="snWarning"
      type="warning"
      :closable="false"
      show-icon
      style="margin-top: 10px"
    />

    <template #footer>
      <span class="footer-total muted">本次合计 {{ totalQty }} 件</span>
      <el-button @click="close">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">确认借出</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { requestApi } from '@/api'
import { idempotencyKey, listOf, pick, toNumber } from '@/utils/format'
import SnPicker from './SnPicker.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  request: { type: Object, default: null }
})
const emit = defineEmits(['update:modelValue', 'submitted'])

const loading = ref(false)
const submitting = ref(false)
const rows = ref([])
const snPool = ref([])
const snWarning = ref('')

const totalQty = computed(() => rows.value.reduce((sum, row) => sum + toNumber(row.qty), 0))

function normalizeSnPayload(data) {
  const list = Array.isArray(data)
    ? data
    : listOf(data, 'sns').length
      ? listOf(data, 'sns')
      : listOf(data, 'items')
  const pool = []
  for (const row of list) {
    if (!row) continue
    if (typeof row === 'string') {
      pool.push({ sn: row, material_id: null, status: 'in_stock' })
      continue
    }
    const inner = Array.isArray(row.sns) ? row.sns : null
    if (inner) {
      for (const sn of inner) {
        if (typeof sn === 'string') {
          pool.push({ sn, material_id: pick(row, ['material_id', 'id']), status: 'in_stock' })
        } else {
          pool.push({
            sn: sn.sn,
            material_id: pick(sn, ['material_id'], pick(row, ['material_id'])),
            status: pick(sn, ['status'], 'in_stock')
          })
        }
      }
      continue
    }
    pool.push({
      sn: row.sn,
      material_id: pick(row, ['material_id']),
      status: pick(row, ['status'], 'in_stock')
    })
  }
  return pool.filter((item) => item.sn)
}

function snOptions(row) {
  return snPool.value
    .filter((item) => item.material_id == null || String(item.material_id) === String(row.material_id))
    .map((item) => ({
      sn: item.sn,
      status: item.status,
      status_label: item.status === 'in_stock' ? '在库' : '不可选',
      disabled: item.status !== 'in_stock'
    }))
}

function buildRows(detail) {
  const items = (detail && detail.items) || []
  return items.map((item) => {
    const owed = pick(item, ['owed_qty', 'remain_qty'], Math.max(toNumber(item.apply_qty) - toNumber(item.lent_qty), 0))
    return {
      id: item.id,
      item_id: item.id,
      material_id: item.material_id,
      pn: item.pn,
      name: item.name,
      sn_managed: Boolean(item.sn_managed),
      apply_qty: toNumber(item.apply_qty),
      lent_qty: toNumber(item.lent_qty),
      owed_qty: toNumber(owed),
      qty: Math.max(toNumber(owed), 0),
      sns: []
    }
  })
}

async function loadSns() {
  if (!props.request || !props.request.id) return
  loading.value = true
  snWarning.value = ''
  try {
    const data = await requestApi.sns(props.request.id)
    snPool.value = normalizeSnPayload(data)
    if (!snPool.value.length) {
      const hasSnRows = rows.value.some((row) => row.sn_managed && row.owed_qty > 0)
      if (hasSnRows) snWarning.value = '未获取到可用序列号，请确认后端 SN 台账是否存在在库记录。'
    }
  } catch (err) {
    snPool.value = []
    snWarning.value = err && err.message ? `序列号加载失败：${err.message}` : '序列号加载失败'
  } finally {
    loading.value = false
  }
}

async function onOpen() {
  rows.value = buildRows(props.request)
  await loadSns()
}

function close() {
  emit('update:modelValue', false)
}

async function submit() {
  const payloadRows = rows.value.filter((row) => toNumber(row.qty) > 0)
  if (!payloadRows.length) {
    ElMessage.warning('请填写本次借出数量')
    return
  }
  for (const row of payloadRows) {
    if (row.qty > row.owed_qty) {
      ElMessage.warning(`${row.pn} 本次借出数量不能超过剩余未借数量`)
      return
    }
    if (row.sn_managed && row.sns.length !== row.qty) {
      ElMessage.warning(`${row.pn} 需选择与数量一致的 SN（当前 ${row.sns.length}/${row.qty}）`)
      return
    }
  }
  try {
    await ElMessageBox.confirm(
      `本次确认借出 ${totalQty.value} 件物料，确认后立即扣减可借数量并记录借出时间。`,
      '确认借出',
      { type: 'warning', confirmButtonText: '确认借出', cancelButtonText: '取消' }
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
    const result = await requestApi.lend(props.request.id, payload)
    ElMessage.success('已确认借出')
    emit('submitted', result, payload)
    close()
  } catch (err) {
    /* 错误提示已由拦截器展示 */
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
