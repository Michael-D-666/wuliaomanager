<template>
  <div class="mm-page">
    <PageHeader title="项目物料清单" subtitle="清单数量即本项目库存上限与可借额度，变更全程留痕">
      <template #extra>
        <el-select v-model="projectId" placeholder="选择项目" filterable style="width: 220px" @change="onProjectChange">
          <el-option v-for="item in projectOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
      </template>
      <template #actions>
        <el-button @click="downloadTemplate">下载模板</el-button>
        <el-upload
          :show-file-list="false"
          :http-request="doImport"
          :auto-upload="true"
          accept=".csv,text/csv"
          style="display: inline-block"
        >
          <el-button :loading="importing">导入 CSV</el-button>
        </el-upload>
        <el-button type="primary" @click="openCreate">新增行</el-button>
      </template>
    </PageHeader>

    <el-alert
      v-if="importResult"
      :type="importErrors.length ? 'warning' : 'success'"
      :closable="true"
      show-icon
      @close="importResult = null"
    >
      <template #title>
        导入完成：新增 {{ importResult.created || 0 }}，更新 {{ importResult.updated || 0 }}，跳过
        {{ importResult.skipped || 0 }}，错误 {{ importErrors.length }}
      </template>
    </el-alert>

    <div v-if="importErrors.length" class="card">
      <div class="card-title"><span>导入错误明细</span></div>
      <el-table :data="importErrors" size="small" max-height="220">
        <el-table-column label="行号" width="80">
          <template #default="{ row }">{{ row.line || row.row || '—' }}</template>
        </el-table-column>
        <el-table-column label="料号" width="160">
          <template #default="{ row }">{{ row.pn || '—' }}</template>
        </el-table-column>
        <el-table-column label="原因" min-width="240">
          <template #default="{ row }">{{ row.message || row.reason || '—' }}</template>
        </el-table-column>
      </el-table>
    </div>

    <el-empty v-if="!projectId" description="请选择项目" />

    <template v-if="projectId">
      <div class="card">
        <el-tabs v-model="tab" @tab-change="onTabChange">
          <el-tab-pane label="物料清单" name="rows">
            <div class="filter-bar">
              <el-input
                v-model="keyword"
                placeholder="料号 / 名称 / 规格"
                clearable
                style="width: 240px"
                @keyup.enter="onKeyword"
                @clear="onKeyword"
              />
              <el-button type="primary" @click="onKeyword">查询</el-button>
              <span class="spacer"></span>
              <span class="muted" style="font-size: 12px">共 {{ filteredRows.length }} 行</span>
            </div>
            <el-table :data="pagedRows" v-loading="loading" size="small" style="margin-top: 12px">
              <el-table-column prop="pn" label="料号" width="140" />
              <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
              <el-table-column prop="spec" label="规格" min-width="120" show-overflow-tooltip />
              <el-table-column prop="unit" label="单位" width="66" />
              <el-table-column label="SN管理" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.sn_managed ? 'primary' : 'info'">{{ row.sn_managed ? '是' : '否' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="清单数量" width="95" align="right">
                <template #default="{ row }">{{ fmtInt(row.list_qty) }}</template>
              </el-table-column>
              <el-table-column label="在借" width="80" align="right">
                <template #default="{ row }">{{ fmtInt(row.borrowed_qty) }}</template>
              </el-table-column>
              <el-table-column label="剩余额度" width="95" align="right">
                <template #default="{ row }">{{ fmtInt(remainQuota(row)) }}</template>
              </el-table-column>
              <el-table-column label="账面总量" width="95" align="right">
                <template #default="{ row }">{{ fmtInt(row.total_qty) }}</template>
              </el-table-column>
              <el-table-column label="可借" width="80" align="right">
                <template #default="{ row }">{{ fmtInt(row.available_qty) }}</template>
              </el-table-column>
              <el-table-column label="在库片数" width="95" align="right">
                <template #default="{ row }">
                  <span v-if="row.sn_managed">{{ fmtInt(row.in_stock_sn) }}</span>
                  <span v-else class="muted">—</span>
                </template>
              </el-table-column>
              <el-table-column label="用途" min-width="120" show-overflow-tooltip>
                <template #default="{ row }">{{ row.usage || '—' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="130" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeRow(row)">删除</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <el-empty description="该项目清单为空，请导入或新增" :image-size="80" />
              </template>
            </el-table>
            <div class="pager">
              <el-pagination
                v-model:current-page="page"
                v-model:page-size="pageSize"
                :total="filteredRows.length"
                :page-sizes="[10, 20, 50, 100]"
                layout="total, sizes, prev, pager, next"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="变更记录" name="changes">
            <el-table :data="pagedChanges" v-loading="changesLoading" size="small">
              <el-table-column label="时间" width="155">
                <template #default="{ row }">{{ fmtDateTime(row.created_at) }}</template>
              </el-table-column>
              <el-table-column prop="pn" label="料号" width="150" />
              <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
              <el-table-column label="动作" width="100">
                <template #default="{ row }">{{ actionLabel(row.action) }}</template>
              </el-table-column>
              <el-table-column label="变更前" width="90" align="right">
                <template #default="{ row }">{{ fmtInt(row.before_qty) }}</template>
              </el-table-column>
              <el-table-column label="变更后" width="90" align="right">
                <template #default="{ row }">{{ fmtInt(row.after_qty) }}</template>
              </el-table-column>
              <el-table-column label="操作人" width="110">
                <template #default="{ row }">{{ row.operator_name || '—' }}</template>
              </el-table-column>
              <el-table-column label="备注" min-width="200" show-overflow-tooltip>
                <template #default="{ row }">{{ row.remark || '—' }}</template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无变更记录" :image-size="80" />
              </template>
            </el-table>
            <div class="pager">
              <el-pagination
                v-model:current-page="changePage"
                v-model:page-size="changePageSize"
                :total="changes.length"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
              />
            </div>
          </el-tab-pane>
        </el-tabs>
      </div>
    </template>

    <el-dialog v-model="editVisible" :title="editing.id ? '编辑清单行' : '新增清单行'" width="600px">
      <el-form :model="editing" label-width="90px">
        <el-form-item v-if="!editing.id" label="物料" required>
          <el-select
            v-model="editing.material_id"
            filterable
            remote
            :remote-method="searchMaterials"
            placeholder="输入料号或名称搜索物料字典"
            style="width: 100%"
            @change="onMaterialChange"
          >
            <el-option
              v-for="item in materialOptions"
              :key="item.id"
              :label="`${item.pn} · ${item.name || ''}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="料号">
          <span class="mono">{{ editing.pn }}</span>
          <span class="muted" style="margin-left: 8px">{{ editing.name }}</span>
        </el-form-item>
        <el-form-item label="清单数量" required>
          <el-input-number v-model="editing.list_qty" :min="0" :max="99999" style="width: 100%" />
          <div v-if="editing.borrowed_qty" class="muted" style="font-size: 12px">
            当前在借 {{ editing.borrowed_qty }}，账面总量 {{ editing.total_qty }}，清单数量不能低于在借数量
          </div>
        </el-form-item>
        <el-form-item label="用途">
          <el-input v-model="editing.usage" maxlength="60" placeholder="如：样机测试" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="editing.note" maxlength="120" placeholder="可填写变更原因" />
        </el-form-item>
      </el-form>
      <el-alert v-if="blockInfo.length" type="error" :closable="false" show-icon title="操作被拦截，请先处理下列在借或库存占用">
        <el-table :data="blockInfo" size="small" max-height="180">
          <el-table-column label="料号" width="140">
            <template #default="{ row }">{{ row.pn || '—' }}</template>
          </el-table-column>
          <el-table-column label="在借" width="80" align="right">
            <template #default="{ row }">{{ fmtInt(row.borrowed_qty) }}</template>
          </el-table-column>
          <el-table-column label="账面总量" width="95" align="right">
            <template #default="{ row }">{{ fmtInt(row.total_qty) }}</template>
          </el-table-column>
          <el-table-column label="原因" min-width="200">
            <template #default="{ row }">{{ row.reason || '—' }}</template>
          </el-table-column>
        </el-table>
      </el-alert>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveRow">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { bomApi, downloadFile, materialApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, fmtInt, listOf, pick, toNumber } from '@/utils/format'

const meta = useMetaStore()

const projectId = ref(null)
const tab = ref('rows')
const allRows = ref([])
const keyword = ref('')
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const importing = ref(false)
const importResult = ref(null)

const changes = ref([])
const changePage = ref(1)
const changePageSize = ref(20)
const changesLoading = ref(false)

const editVisible = ref(false)
const saving = ref(false)
const materialOptions = ref([])
const blockInfo = ref([])
const editing = reactive({
  id: null,
  material_id: null,
  pn: '',
  name: '',
  list_qty: 0,
  borrowed_qty: 0,
  total_qty: 0,
  usage: '',
  note: ''
})

const projectOptions = computed(() =>
  (meta.projects || []).map((item) => ({ value: item.id, label: item.name || item.code || `项目 ${item.id}` }))
)

const filteredRows = computed(() => {
  const text = keyword.value.trim().toLowerCase()
  if (!text) return allRows.value
  return allRows.value.filter((row) =>
    [row.pn, row.name, row.spec, row.category]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(text))
  )
})

const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredRows.value.slice(start, start + pageSize.value)
})

const pagedChanges = computed(() => {
  const start = (changePage.value - 1) * changePageSize.value
  return changes.value.slice(start, start + changePageSize.value)
})

const importErrors = computed(() => {
  const errors = importResult.value && importResult.value.errors
  if (!errors) return []
  return Array.isArray(errors) ? errors : listOf(errors)
})

function remainQuota(row) {
  return pick(row, ['remain_list_qty'], Math.max(toNumber(row.list_qty) - toNumber(row.borrowed_qty), 0))
}

function actionLabel(action) {
  return { create: '新增', update: '修改', delete: '删除', import: '导入' }[action] || action || '—'
}

async function load() {
  if (!projectId.value) return
  loading.value = true
  try {
    const data = await bomApi.list({ project_id: projectId.value })
    allRows.value = listOf(data)
  } catch (err) {
    allRows.value = []
  } finally {
    loading.value = false
  }
}

function onKeyword() {
  page.value = 1
}

async function loadChanges() {
  if (!projectId.value) return
  changesLoading.value = true
  try {
    const data = await bomApi.changes({ project_id: projectId.value })
    changes.value = listOf(data)
    changePage.value = 1
  } catch (err) {
    changes.value = []
  } finally {
    changesLoading.value = false
  }
}

function onProjectChange() {
  page.value = 1
  load()
  if (tab.value === 'changes') loadChanges()
}

function onTabChange(name) {
  if (name === 'changes') loadChanges()
}

async function downloadTemplate() {
  try {
    await downloadFile('/bom/template', {}, 'bom_template.csv')
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function doImport(options) {
  if (!projectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  const formData = new FormData()
  formData.append('file', options.file)
  formData.append('project_id', projectId.value)
  importing.value = true
  importResult.value = null
  try {
    const data = await bomApi.importCsv(formData)
    importResult.value = data || { created: 0, updated: 0, skipped: 0, errors: [] }
    ElMessage.success('导入完成')
    load()
    if (tab.value === 'changes') loadChanges()
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    importing.value = false
  }
}

function openCreate() {
  if (!projectId.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  Object.assign(editing, {
    id: null,
    material_id: null,
    pn: '',
    name: '',
    list_qty: 1,
    borrowed_qty: 0,
    total_qty: 0,
    usage: '',
    note: ''
  })
  blockInfo.value = []
  editVisible.value = true
  searchMaterials('')
}

function openEdit(row) {
  Object.assign(editing, {
    id: row.id,
    material_id: row.material_id,
    pn: row.pn,
    name: row.name,
    list_qty: toNumber(row.list_qty),
    borrowed_qty: toNumber(row.borrowed_qty),
    total_qty: toNumber(row.total_qty),
    usage: row.usage || '',
    note: row.note || ''
  })
  blockInfo.value = []
  editVisible.value = true
}

function onMaterialChange(id) {
  const found = materialOptions.value.find((item) => item.id === id)
  if (found) {
    editing.pn = found.pn
    editing.name = found.name
  }
}

async function searchMaterials(text) {
  try {
    const data = await materialApi.list({ keyword: text || undefined, page: 1, page_size: 100 })
    const rows = listOf(data)
    const needle = (text || '').trim().toLowerCase()
    materialOptions.value = needle
      ? rows.filter((item) =>
          [item.pn, item.name].filter(Boolean).some((value) => String(value).toLowerCase().includes(needle))
        )
      : rows
  } catch (err) {
    materialOptions.value = []
  }
}

function extractBlock(err) {
  const extra = (err && err.extra) || (err && err.data && (err.data.extra || err.data)) || null
  const list = extra && (extra.rows || extra.items || extra.borrowings || extra.gaps)
  return Array.isArray(list) ? list : []
}

async function saveRow() {
  if (!editing.material_id) {
    ElMessage.warning('请选择物料')
    return
  }
  if (toNumber(editing.list_qty) < 0) {
    ElMessage.warning('清单数量不能为负')
    return
  }
  saving.value = true
  blockInfo.value = []
  try {
    if (editing.id) {
      await bomApi.updateRow(editing.id, {
        list_qty: toNumber(editing.list_qty),
        usage: editing.usage,
        note: editing.note
      })
      ElMessage.success('已保存')
    } else {
      await bomApi.createRow({
        project_id: projectId.value,
        material_id: editing.material_id,
        list_qty: toNumber(editing.list_qty),
        usage: editing.usage,
        note: editing.note
      })
      ElMessage.success('已新增')
    }
    editVisible.value = false
    load()
  } catch (err) {
    const list = extractBlock(err)
    if (list.length) blockInfo.value = list
  } finally {
    saving.value = false
  }
}

async function removeRow(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除清单行 ${row.pn}？存在在借数量或账面总量不为 0 时会被拦截。`,
      '删除清单行',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch (err) {
    return
  }
  try {
    await bomApi.deleteRow(row.id)
    ElMessage.success('已删除')
    load()
  } catch (err) {
    const list = extractBlock(err)
    if (list.length) {
      blockInfo.value = list
      Object.assign(editing, {
        id: null,
        material_id: row.material_id,
        pn: row.pn,
        name: row.name,
        list_qty: toNumber(row.list_qty),
        borrowed_qty: toNumber(row.borrowed_qty),
        total_qty: toNumber(row.total_qty),
        usage: row.usage || '',
        note: row.note || ''
      })
      editVisible.value = true
    }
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
  const managed = meta.projects.filter((item) => item.is_pm)
  projectId.value = (managed[0] || meta.projects[0] || {}).id || null
  if (projectId.value) load()
})
</script>
