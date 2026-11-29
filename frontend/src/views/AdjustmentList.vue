<template>
  <div class="mm-page">
    <PageHeader title="冲正与调整单" subtitle="系统不提供直接修改库存数量，异常通过调整单处理并留痕">
      <template #actions>
        <el-button type="primary" @click="openCreate()">新建调整单</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-select v-model="filters.project_id" placeholder="项目" clearable filterable style="width: 200px" @change="reload">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="filters.doc_no" placeholder="单号" clearable style="width: 190px" @keyup.enter="reload" @clear="reload" />
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column prop="doc_no" label="单号" width="180">
          <template #default="{ row }"><span class="mono">{{ row.doc_no || '—' }}</span></template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目" min-width="150" show-overflow-tooltip />
        <el-table-column prop="pn" label="料号" width="140" />
        <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
        <el-table-column label="SN" width="130">
          <template #default="{ row }"><span class="mono">{{ row.sn || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="方向" width="90">
          <template #default="{ row }">
            <StatusTag :status="row.direction" :label="row.direction === 'in' ? '增加' : '减少'" />
          </template>
        </el-table-column>
        <el-table-column label="数量" width="80" align="right">
          <template #default="{ row }">{{ fmtInt(row.qty) }}</template>
        </el-table-column>
        <el-table-column label="关联流水" width="100" align="right">
          <template #default="{ row }">{{ row.ref_txn_id || '—' }}</template>
        </el-table-column>
        <el-table-column prop="reason" label="原因" min-width="180" show-overflow-tooltip />
        <el-table-column label="操作人" width="110">
          <template #default="{ row }">{{ row.operator_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无调整单" :image-size="80" />
        </template>
      </el-table>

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

    <el-dialog v-model="createVisible" title="新建调整单" width="640px" :close-on-click-modal="false">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="减少数量时可用数量必须充足；调整会生成新的流水，原流水保留"
        style="margin-bottom: 14px"
      />
      <el-form :model="form" label-width="90px">
        <el-form-item label="项目" required>
          <el-select v-model="form.project_id" filterable style="width: 100%" @change="loadBom">
            <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="物料" required>
          <el-select v-model="form.material_id" filterable style="width: 100%" placeholder="选择项目清单中的物料">
            <el-option
              v-for="item in bomRows"
              :key="item.material_id"
              :label="`${item.pn} · ${item.name || ''}（可借 ${item.available_qty}）`"
              :value="item.material_id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="方向" required>
          <el-radio-group v-model="form.direction">
            <el-radio-button value="in">增加</el-radio-button>
            <el-radio-button value="out">减少</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="数量" required>
          <el-input-number v-model="form.qty" :min="1" style="width: 100%" />
        </el-form-item>
        <el-form-item label="SN（可选）">
          <el-input v-model="form.sn" placeholder="SN（可选，按单件调整时填写）" clearable />
        </el-form-item>
        <el-form-item label="关联流水">
          <el-input-number v-model="form.ref_txn_id" :min="0" :controls="false" placeholder="可选，填写原流水 ID" style="width: 100%" />
        </el-form-item>
        <el-form-item label="原因" required>
          <el-input v-model="form.reason" type="textarea" :rows="2" maxlength="200" show-word-limit placeholder="必填，说明调整原因" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">确认提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { adjustmentApi, bomApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, toNumber, totalOf } from '@/utils/format'

const meta = useMetaStore()
const route = useRoute()

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const filters = reactive({ project_id: null, doc_no: '' })

const createVisible = ref(false)
const submitting = ref(false)
const bomRows = ref([])
const form = reactive({
  project_id: null,
  material_id: null,
  direction: 'in',
  qty: 1,
  ref_txn_id: 0,
  sn: '',
  reason: ''
})

const projectOptions = computed(() => meta.projectOptions)

async function load() {
  loading.value = true
  try {
    const data = await adjustmentApi.list({
      project_id: filters.project_id || undefined,
      doc_no: filters.doc_no || undefined,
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

async function loadBom() {
  if (!form.project_id) return
  try {
    const data = await bomApi.list({ project_id: form.project_id, page: 1, page_size: 500 })
    bomRows.value = listOf(data)
  } catch (err) {
    bomRows.value = []
  }
}

function openCreate(prefill = {}) {
  form.project_id = prefill.project_id || filters.project_id || meta.projects[0]?.id || null
  form.material_id = prefill.material_id || null
  form.direction = prefill.direction || 'in'
  form.qty = prefill.qty || 1
  form.ref_txn_id = 0
  form.sn = prefill.sn || ''
  form.reason = prefill.reason || ''
  createVisible.value = true
  loadBom()
}

/** 从库存等页面跳转时带 query 预填并直接打开新建弹窗。 */
function applyQuery() {
  const query = route.query || {}
  const projectId = query.project_id ? toNumber(query.project_id) : null
  const materialId = query.material_id ? toNumber(query.material_id) : null
  const sn = query.sn ? String(query.sn) : ''
  if (!projectId && !materialId && !sn) return
  openCreate({
    project_id: projectId || null,
    material_id: materialId || null,
    sn,
    direction: 'out',
    reason: sn ? `SN ${sn} 账面调整` : ''
  })
}

async function submit() {
  if (!form.project_id || !form.material_id) {
    ElMessage.warning('请选择项目与物料')
    return
  }
  if (toNumber(form.qty) <= 0) {
    ElMessage.warning('调整数量必须大于 0')
    return
  }
  if (!form.reason.trim()) {
    ElMessage.warning('原因必填')
    return
  }
  try {
    await ElMessageBox.confirm('确认提交调整单？提交后将生成库存流水。', '提交调整单', { type: 'warning' })
  } catch (err) {
    return
  }
  submitting.value = true
  try {
    await adjustmentApi.create({
      project_id: form.project_id,
      material_id: form.material_id,
      direction: form.direction,
      qty: toNumber(form.qty),
      reason: form.reason.trim(),
      sn: form.sn.trim() || undefined,
      ref_txn_id: form.ref_txn_id || undefined
    })
    ElMessage.success('调整单已提交')
    createVisible.value = false
    load()
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  if (!meta.projects.length) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 忽略 */
    }
  }
  load()
  applyQuery()
})

watch(
  () => route.query,
  () => applyQuery()
)
</script>
