<template>
  <el-dialog
    :model-value="modelValue"
    title="还料告知"
    width="820px"
    :close-on-click-modal="false"
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="onOpen"
  >
    <div v-if="request" class="req-head">
      <span>单号 <b class="mono">{{ request.doc_no || '—' }}</b></span>
      <span>项目 {{ request.project_name || '—' }}</span>
      <span class="muted">告知仅通知 PM 确认归还，不改变库存</span>
    </div>

    <el-table :data="rows" size="small" max-height="380">
      <el-table-column prop="pn" label="料号" width="150" />
      <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
      <el-table-column label="SN" width="60">
        <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
      </el-table-column>
      <el-table-column prop="lent_qty" label="借出" width="70" align="right" />
      <el-table-column prop="returned_qty" label="已归还" width="78" align="right" />
      <el-table-column prop="owed_qty" label="未结清" width="80" align="right" />
      <el-table-column label="本次告知数量" width="140">
        <template #default="{ row }">
          <el-input-number v-model="row.qty" :min="0" :max="row.owed_qty" size="small" controls-position="right" style="width: 100%" />
        </template>
      </el-table-column>
      <el-table-column label="归还 SN" min-width="220">
        <template #default="{ row }">
          <SnPicker v-if="row.sn_managed" v-model="row.sns" :options="row.snOptions" placeholder="选择归还 SN" />
          <span v-else class="muted">按数量告知</span>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有需要归还的物料" :image-size="70" />
      </template>
    </el-table>

    <template #footer>
      <span class="muted" style="margin-right: 12px; font-size: 12px">合计 {{ totalQty }} 件</span>
      <el-button @click="close">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">提交告知</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { requestApi } from '@/api'
import { pick, snList, toNumber } from '@/utils/format'
import SnPicker from './SnPicker.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  request: { type: Object, default: null }
})
const emit = defineEmits(['update:modelValue', 'submitted'])

const rows = ref([])
const submitting = ref(false)

const totalQty = computed(() => rows.value.reduce((sum, row) => sum + toNumber(row.qty), 0))

function buildRows(detail) {
  const items = (detail && detail.items) || []
  return items
    .map((item) => {
      const owed = pick(
        item,
        ['owed_qty', 'unsettled_qty'],
        Math.max(toNumber(item.lent_qty) - toNumber(item.returned_qty), 0)
      )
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
        snOptions: snList(item.sns).map((sn) => ({ sn, status: 'borrowed', hint: '借出中' }))
      }
    })
    .filter((row) => row.owed_qty > 0)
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
    ElMessage.warning('请填写本次告知归还的数量')
    return
  }
  for (const row of payloadRows) {
    if (row.sn_managed && row.sns.length !== toNumber(row.qty)) {
      ElMessage.warning(`${row.pn} 需选择与数量一致的 SN（当前 ${row.sns.length}/${row.qty}）`)
      return
    }
  }
  submitting.value = true
  try {
    const payload = {
      items: payloadRows.map((row) => ({
        item_id: row.item_id,
        material_id: row.material_id,
        qty: toNumber(row.qty),
        sns: row.sn_managed ? row.sns : []
      }))
    }
    const result = await requestApi.returnNotice(props.request.id, payload)
    ElMessage.success('已告知 PM，等待确认归还')
    emit('submitted', result, payload)
    close()
  } catch (err) {
    /* 拦截器提示 */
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
</style>
