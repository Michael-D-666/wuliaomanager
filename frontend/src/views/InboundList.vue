<template>
  <div class="mm-page">
    <PageHeader title="入库单" subtitle="入库单生效后增加账面总量与可借数量">
      <template #actions>
        <el-button type="primary" @click="openCreate">新建入库单</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-select v-model="filters.project_id" placeholder="项目" clearable filterable style="width: 200px" @change="reload">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="filters.keyword" placeholder="单号 / 来源" clearable style="width: 220px" @keyup.enter="reload" @clear="reload" />
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="expand-box">
              <el-table :data="row.items || []" size="small">
                <el-table-column prop="pn" label="料号" width="150" />
                <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
                <el-table-column label="数量" width="90" align="right">
                  <template #default="scope">{{ fmtInt(scope.row.qty) }}</template>
                </el-table-column>
                <el-table-column label="SN" min-width="240">
                  <template #default="scope">
                    <div v-if="snList(scope.row.sns).length" class="tag-list">
                      <el-tag v-for="sn in snList(scope.row.sns)" :key="sn" size="small" type="info">{{ sn }}</el-tag>
                    </div>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="doc_no" label="单号" width="180">
          <template #default="{ row }"><span class="mono">{{ row.doc_no || '—' }}</span></template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目" min-width="150" show-overflow-tooltip />
        <el-table-column prop="source" label="来源" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source || '—' }}</template>
        </el-table-column>
        <el-table-column label="物料行数" width="90" align="right">
          <template #default="{ row }">{{ fmtInt((row.items || []).length) }}</template>
        </el-table-column>
        <el-table-column label="合计数量" width="95" align="right">
          <template #default="{ row }">{{ fmtInt(sumQty(row)) }}</template>
        </el-table-column>
        <el-table-column label="经办人" width="110">
          <template #default="{ row }">{{ row.operator_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="时间" width="150">
          <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.remark || '—' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无入库单" :image-size="80" />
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

    <el-dialog v-model="createVisible" title="新建入库单" width="880px" :close-on-click-modal="false">
      <el-form label-width="80px">
        <el-row :gutter="12">
          <el-col :span="10">
            <el-form-item label="项目" required>
              <el-select v-model="form.project_id" filterable style="width: 100%" @change="loadBom">
                <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="14">
            <el-form-item label="来源">
              <el-input v-model="form.source" maxlength="60" placeholder="如：采购到货 / 项目调拨" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="备注">
          <el-input v-model="form.remark" maxlength="120" placeholder="可填写批次或说明" />
        </el-form-item>
      </el-form>

      <el-table :data="form.items" size="small" v-loading="bomLoading">
        <el-table-column label="物料" min-width="240">
          <template #default="{ row }">
            <el-select v-model="row.material_id" filterable placeholder="选择物料" style="width: 100%" @change="(v) => onMaterialChange(row, v)">
              <el-option v-for="item in bomRows" :key="item.material_id" :label="`${item.pn} · ${item.name || ''}`" :value="item.material_id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="数量" width="130">
          <template #default="{ row }">
            <el-input-number v-model="row.qty" :min="1" size="small" controls-position="right" style="width: 100%" />
          </template>
        </el-table-column>
        <el-table-column label="SN（每行一个，需与数量一致）" min-width="260">
          <template #default="{ row }">
            <el-input
              v-model="row.snsText"
              type="textarea"
              :rows="2"
              :disabled="!row.sn_managed"
              :placeholder="row.sn_managed ? '多行粘贴，每行一个 SN，如 SN001 换行 SN002' : '该料号不按序列号管理'"
            />
            <div v-if="row.sn_managed" class="muted" style="font-size: 11px">
              已填 {{ snList(row.snsText).length }} 个 / 数量 {{ row.qty }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="70">
          <template #default="{ $index }">
            <el-button link type="danger" size="small" @click="form.items.splice($index, 1)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-button style="margin-top: 10px" @click="addItem">添加物料行</el-button>

      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">提交入库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { bomApi, inboundApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, snList, toNumber, totalOf } from '@/utils/format'

const meta = useMetaStore()

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const filters = reactive({ project_id: null, keyword: '' })

const createVisible = ref(false)
const submitting = ref(false)
const bomLoading = ref(false)
const bomRows = ref([])
const form = reactive({ project_id: null, source: '', remark: '', items: [] })

const projectOptions = computed(() => meta.projectOptions)

function sumQty(row) {
  return (row.items || []).reduce((sum, item) => sum + toNumber(item.qty), 0)
}

async function load() {
  loading.value = true
  try {
    const data = await inboundApi.list({
      project_id: filters.project_id || undefined,
      keyword: filters.keyword || undefined,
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
  bomLoading.value = true
  try {
    const data = await bomApi.list({ project_id: form.project_id, page: 1, page_size: 500 })
    bomRows.value = listOf(data)
  } catch (err) {
    bomRows.value = []
  } finally {
    bomLoading.value = false
  }
}

function addItem() {
  form.items.push({ material_id: null, qty: 1, snsText: '', sn_managed: false })
}

function onMaterialChange(row, materialId) {
  const found = bomRows.value.find((item) => item.material_id === materialId)
  row.sn_managed = Boolean(found && found.sn_managed)
  if (!row.sn_managed) row.snsText = ''
}

function openCreate() {
  form.project_id = filters.project_id || meta.projects[0]?.id || null
  form.source = ''
  form.remark = ''
  form.items = []
  addItem()
  createVisible.value = true
  loadBom()
}

async function submit() {
  if (!form.project_id) {
    ElMessage.warning('请选择项目')
    return
  }
  const items = form.items.filter((row) => row.material_id)
  if (!items.length) {
    ElMessage.warning('请至少添加一条物料行')
    return
  }
  for (const row of items) {
    if (toNumber(row.qty) <= 0) {
      ElMessage.warning('入库数量必须大于 0')
      return
    }
    const sns = snList(row.snsText)
    if (row.sn_managed && sns.length !== toNumber(row.qty)) {
      ElMessage.warning(`SN 数量（${sns.length}）必须与入库数量（${row.qty}）一致`)
      return
    }
  }
  try {
    await ElMessageBox.confirm('确认提交入库单？生效后账面总量与可借数量将增加。', '提交入库单', {
      type: 'warning'
    })
  } catch (err) {
    return
  }
  submitting.value = true
  try {
    await inboundApi.create({
      project_id: form.project_id,
      source: form.source,
      remark: form.remark,
      items: items.map((row) => ({
        material_id: row.material_id,
        qty: toNumber(row.qty),
        sns: snList(row.snsText)
      }))
    })
    ElMessage.success('入库单已提交')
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
})
</script>

<style scoped>
.expand-box {
  padding: 8px 16px 12px 40px;
  background: var(--mm-primary-soft);
}
</style>
