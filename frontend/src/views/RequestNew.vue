<template>
  <div class="mm-page">
    <PageHeader title="新建借料申请" subtitle="选择项目 → 从清单选料 → 填写数量与用途">
      <template #actions>
        <el-button @click="$router.back()">返回</el-button>
      </template>
    </PageHeader>

    <el-alert
      v-if="gaps.length"
      type="error"
      :closable="false"
      show-icon
      title="提交未通过校验，请按下列缺口调整数量或联系 PM 修改清单"
    />

    <div v-if="gaps.length" class="card">
      <el-table :data="gaps" size="small">
        <el-table-column label="料号" width="150">
          <template #default="{ row }">{{ pick(row, ['pn', 'material_pn'], '—') }}</template>
        </el-table-column>
        <el-table-column label="需要数量" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['need', 'required', 'need_qty', 'apply_qty'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="可用数量" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['available', 'available_qty', 'stock'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="剩余额度" width="110" align="right">
          <template #default="{ row }">{{ fmtInt(pick(row, ['remain_list_qty', 'list_remain', 'remain', 'quota'], 0)) }}</template>
        </el-table-column>
        <el-table-column label="原因" min-width="180">
          <template #default="{ row }">{{ pick(row, ['reason', 'message', 'msg'], '—') }}</template>
        </el-table-column>
      </el-table>
    </div>

    <div class="card">
      <el-form label-width="90px">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-form-item label="项目" required>
              <el-select v-model="projectId" placeholder="选择本人参与且进行中的项目" filterable style="width: 100%" @change="loadBom">
                <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="14">
            <el-form-item label="用途" required>
              <el-input v-model="purpose" maxlength="120" show-word-limit placeholder="说明借料用途，如：样机联调测试" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
    </div>

    <div class="card">
      <div class="card-title">
        <span>项目物料清单</span>
        <span class="sub">勾选后可填写申请数量，数量不能超过剩余额度与可用数量</span>
      </div>
      <el-table
        :data="bomRows"
        v-loading="loadingBom"
        size="small"
        @selection-change="onSelectionChange"
        row-key="id"
      >
        <el-table-column type="selection" width="46" :selectable="isSelectable" />
        <el-table-column prop="pn" label="料号" width="150" />
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column prop="spec" label="规格" min-width="130" show-overflow-tooltip />
        <el-table-column label="SN" width="60">
          <template #default="{ row }">{{ row.sn_managed ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="清单数量" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(row.list_qty) }}</template>
        </el-table-column>
        <el-table-column label="可借" width="80" align="right">
          <template #default="{ row }">{{ fmtInt(row.available_qty) }}</template>
        </el-table-column>
        <el-table-column label="在借" width="80" align="right">
          <template #default="{ row }">{{ fmtInt(row.borrowed_qty) }}</template>
        </el-table-column>
        <el-table-column label="剩余额度" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(remainQuota(row)) }}</template>
        </el-table-column>
        <el-table-column label="在库片数" width="95" align="right">
          <template #default="{ row }">
            <span v-if="row.sn_managed">{{ inStock(row) }}</span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="用途" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.usage || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty :description="projectId ? '该项目清单为空，请联系 PM 导入清单' : '请先选择项目'" :image-size="80" />
        </template>
      </el-table>
    </div>

    <div class="card">
      <div class="card-title">
        <span>已选物料</span>
        <span class="sub">共 {{ selected.length }} 项 / {{ totalQty }} 件</span>
      </div>
      <el-table :data="selected" size="small">
        <el-table-column prop="pn" label="料号" width="150" />
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column label="可借 / 剩余额度" width="150">
          <template #default="{ row }">{{ fmtInt(row.available_qty) }} / {{ fmtInt(remainQuota(row)) }}</template>
        </el-table-column>
        <el-table-column label="申请数量" width="150">
          <template #default="{ row }">
            <el-input-number
              v-model="qtyMap[row.id]"
              :min="1"
              :max="maxQty(row)"
              size="small"
              controls-position="right"
              style="width: 100%"
            />
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="请在上方清单中勾选要借用的物料" :image-size="70" />
        </template>
      </el-table>

      <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 14px">
        <el-button @click="$router.push('/requests')">取消</el-button>
        <el-button type="primary" :loading="submitting" :disabled="!selected.length" @click="submit">
          提交申请
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { bomApi, requestApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtInt, listOf, pick, toNumber } from '@/utils/format'

const router = useRouter()
const meta = useMetaStore()

const projectId = ref(null)
const purpose = ref('')
const bomRows = ref([])
const loadingBom = ref(false)
const submitting = ref(false)
const gaps = ref([])
const selected = ref([])
const qtyMap = reactive({})

const projectOptions = computed(() =>
  meta.projects
    .filter((project) => !project.status || project.status === 'active')
    .map((project) => ({ value: project.id, label: project.name || project.code || `项目 ${project.id}` }))
)

const totalQty = computed(() =>
  selected.value.reduce((sum, row) => sum + toNumber(qtyMap[row.id], 0), 0)
)

function remainQuota(row) {
  return pick(row, ['remain_list_qty'], Math.max(toNumber(row.list_qty) - toNumber(row.borrowed_qty), 0))
}

function inStock(row) {
  const value = pick(row, ['in_stock_sn', 'sn_in_stock', 'in_stock_qty', 'available_sn'])
  return value === undefined ? '—' : fmtInt(value)
}

function maxQty(row) {
  const available = toNumber(row.available_qty)
  const remain = toNumber(remainQuota(row))
  return Math.max(Math.min(available, remain), 1)
}

function isSelectable(row) {
  return toNumber(row.available_qty) > 0 && toNumber(remainQuota(row)) > 0
}

function onSelectionChange(selection) {
  selected.value = selection
  for (const row of selection) {
    if (!qtyMap[row.id]) qtyMap[row.id] = 1
  }
}

async function loadBom() {
  if (!projectId.value) {
    bomRows.value = []
    return
  }
  loadingBom.value = true
  gaps.value = []
  try {
    const data = await bomApi.list({ project_id: projectId.value, page: 1, page_size: 500 })
    bomRows.value = listOf(data)
  } catch (err) {
    bomRows.value = []
  } finally {
    loadingBom.value = false
  }
}

function extractGaps(err) {
  const extra =
    (err && err.extra) ||
    (err && err.data && (err.data.extra || err.data)) ||
    null
  const list =
    (extra && (extra.gaps || extra.shortages || extra.items || extra.errors)) || null
  return Array.isArray(list) ? list : []
}

async function submit() {
  if (!projectId.value) {
    ElMessage.warning('请选择项目')
    return
  }
  if (!purpose.value.trim()) {
    ElMessage.warning('请填写用途')
    return
  }
  if (!selected.value.length) {
    ElMessage.warning('请选择要借用的物料')
    return
  }
  const items = []
  for (const row of selected.value) {
    const qty = toNumber(qtyMap[row.id], 0)
    if (qty <= 0) {
      ElMessage.warning(`${row.pn} 申请数量必须大于 0`)
      return
    }
    if (qty > maxQty(row)) {
      ElMessage.warning(`${row.pn} 申请数量不能超过可借 ${row.available_qty} 或剩余额度 ${remainQuota(row)}`)
      return
    }
    items.push({ material_id: row.material_id, qty })
  }
  try {
    await ElMessageBox.confirm(`确认提交 ${items.length} 项物料、合计 ${totalQty.value} 件的借料申请？`, '提交申请', {
      type: 'warning',
      confirmButtonText: '提交',
      cancelButtonText: '取消'
    })
  } catch (err) {
    return
  }
  submitting.value = true
  gaps.value = []
  try {
    const result = await requestApi.create({
      project_id: projectId.value,
      purpose: purpose.value.trim(),
      items
    })
    const resultGaps = result && result.gaps ? result.gaps : []
    if (Array.isArray(resultGaps) && resultGaps.length) {
      gaps.value = resultGaps
      ElMessage.warning('提交未通过校验，请查看缺口明细')
      return
    }
    ElMessage.success('申请已提交，等待 PM 确认')
    const id = result && (result.id || (result.request && result.request.id) || result.request_id)
    if (id) router.push(`/requests/${id}`)
    else router.push('/requests')
  } catch (err) {
    const list = extractGaps(err)
    if (list.length) {
      gaps.value = list
      ElMessage.error('提交未通过校验，请查看缺口明细')
    }
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略，页面提示空状态 */
    }
  }
  if (projectOptions.value.length === 1) {
    projectId.value = projectOptions.value[0].value
    loadBom()
  }
})
</script>
