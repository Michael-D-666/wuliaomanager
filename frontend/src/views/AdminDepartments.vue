<template>
  <div class="mm-page">
    <PageHeader title="部门管理" subtitle="部门编码唯一，停用后不影响历史数据">
      <template #actions>
        <el-button type="primary" @click="openCreate">新建部门</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-input v-model="keyword" placeholder="名称 / 编码" clearable style="width: 220px" @keyup.enter="reload" @clear="reload" />
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table :data="pagedRows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column prop="code" label="编码" width="150" />
        <el-table-column prop="name" label="名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="leader" label="负责人" width="140">
          <template #default="{ row }">{{ row.leader || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.active ? 'success' : 'info'">{{ row.active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link :type="row.active ? 'danger' : 'success'" size="small" @click="toggleActive(row)">
              {{ row.active ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无部门" :image-size="80" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="rows.length"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑部门' : '新建部门'" width="520px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="部门名称" prop="name">
          <el-input v-model="form.name" maxlength="64" />
        </el-form-item>
        <el-form-item label="部门编码" prop="code">
          <el-input v-model="form.code" maxlength="32" placeholder="唯一编码，如 RD" />
        </el-form-item>
        <el-form-item label="负责人">
          <el-input v-model="form.leader" maxlength="32" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { adminApi } from '@/api'
import { listOf, totalOf } from '@/utils/format'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const loading = ref(false)
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return rows.value.slice(start, start + pageSize.value)
})

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref(null)
const form = reactive({ id: null, name: '', code: '', leader: '', active: true })
const rules = {
  name: [{ required: true, message: '请输入部门名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入部门编码', trigger: 'blur' }]
}

async function load() {
  loading.value = true
  try {
    const data = await adminApi.departments({
      keyword: keyword.value || undefined,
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

function openCreate() {
  Object.assign(form, { id: null, name: '', code: '', leader: '', active: true })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    name: row.name,
    code: row.code,
    leader: row.leader || '',
    active: Boolean(row.active)
  })
  dialogVisible.value = true
}

async function save() {
  try {
    await formRef.value.validate()
  } catch (err) {
    return
  }
  saving.value = true
  try {
    const payload = { name: form.name, code: form.code, leader: form.leader, active: form.active }
    if (form.id) {
      await adminApi.updateDepartment(form.id, payload)
      ElMessage.success('已保存')
    } else {
      await adminApi.createDepartment(payload)
      ElMessage.success('已创建')
    }
    dialogVisible.value = false
    load()
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    saving.value = false
  }
}

async function toggleActive(row) {
  const action = row.active ? '停用' : '启用'
  try {
    await ElMessageBox.confirm(`确认${action}部门 ${row.name}？`, `${action}部门`, { type: 'warning' })
  } catch (err) {
    return
  }
  try {
    await adminApi.updateDepartment(row.id, { active: !row.active })
    ElMessage.success(`已${action}`)
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

onMounted(load)
</script>

