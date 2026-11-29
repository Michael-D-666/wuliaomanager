<template>
  <div class="mm-page">
    <PageHeader title="项目管理" subtitle="项目主数据与成员名单，只有成员可申请本项目物料">
      <template #actions>
        <el-button type="primary" @click="openCreate">新建项目</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-input v-model="filters.keyword" placeholder="项目编码 / 名称" clearable style="width: 220px" @keyup.enter="reload" @clear="reload" />
        <el-select v-model="filters.status" placeholder="状态" clearable style="width: 140px" @change="reload">
          <el-option label="进行中" value="active" />
          <el-option label="已结项" value="closed" />
          <el-option label="已归档" value="archived" />
        </el-select>
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table :data="pagedRows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column prop="code" label="编码" width="140" />
        <el-table-column prop="name" label="名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="dept_name" label="所属部门" width="140">
          <template #default="{ row }">{{ row.dept_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="主 PM" width="130" show-overflow-tooltip>
          <template #default="{ row }">
            {{ (row.pm_names && row.pm_names.length ? row.pm_names.join('、') : '—') }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="起止时间" width="200">
          <template #default="{ row }">{{ row.start_date || '—' }} ~ {{ row.end_date || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="primary" size="small" @click="openMembers(row)">成员管理</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无项目" :image-size="80" />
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

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑项目' : '新建项目'" width="560px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="项目编码" prop="code">
          <el-input v-model="form.code" maxlength="32" :disabled="Boolean(form.id)" />
        </el-form-item>
        <el-form-item label="项目名称" prop="name">
          <el-input v-model="form.name" maxlength="64" />
        </el-form-item>
        <el-form-item label="所属部门">
          <el-select v-model="form.dept_id" clearable filterable style="width: 100%">
            <el-option v-for="item in departments" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="进行中" value="active" />
            <el-option label="已结项" value="closed" />
            <el-option label="已归档" value="archived" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始日期">
          <el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="结束日期">
          <el-date-picker v-model="form.end_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="memberVisible" :title="`成员管理 · ${activeProject ? activeProject.name : ''}`" width="720px">
      <div class="filter-bar" style="margin-bottom: 12px">
        <el-select
          v-model="newMember.user_id"
          filterable
          remote
          :remote-method="searchUsers"
          placeholder="搜索用户添加到项目"
          style="width: 260px"
        >
          <el-option v-for="item in userOptions" :key="item.id" :label="`${item.username} · ${item.name || ''}`" :value="item.id" />
        </el-select>
        <el-checkbox v-model="newMember.is_pm">设为主 PM</el-checkbox>
        <el-button type="primary" @click="addMember">添加</el-button>
      </div>

      <el-table :data="members" v-loading="memberLoading" size="small">
        <el-table-column prop="username" label="账号" width="140">
          <template #default="{ row }">{{ row.username || row.user && row.user.username || '—' }}</template>
        </el-table-column>
        <el-table-column label="姓名" width="130">
          <template #default="{ row }">{{ row.name || row.user_name || (row.user && row.user.name) || '—' }}</template>
        </el-table-column>
        <el-table-column label="角色" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_pm ? 'primary' : 'info'">{{ row.is_pm ? '项目 PM' : '成员' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button v-if="!row.is_pm" link type="primary" size="small" @click="setPm(row)">设为主 PM</el-button>
            <el-button link type="danger" size="small" @click="removeMember(row)">移除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无成员" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="memberVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { adminApi } from '@/api'
import { listOf, totalOf } from '@/utils/format'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const departments = ref([])
const filters = reactive({ keyword: '', status: '' })
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return rows.value.slice(start, start + pageSize.value)
})

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref(null)
const form = reactive({ id: null, code: '', name: '', dept_id: null, status: 'active', start_date: null, end_date: null })
const rules = {
  code: [{ required: true, message: '请输入项目编码', trigger: 'blur' }],
  name: [{ required: true, message: '请输入项目名称', trigger: 'blur' }]
}

const memberVisible = ref(false)
const memberLoading = ref(false)
const activeProject = ref(null)
const members = ref([])
const userOptions = ref([])
const newMember = reactive({ user_id: null, is_pm: false })

function memberUserId(row) {
  return row.user_id || row.id || (row.user && row.user.id)
}

async function load() {
  loading.value = true
  try {
    const data = await adminApi.projects({
      keyword: filters.keyword || undefined,
      status: filters.status || undefined,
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

async function loadDepartments() {
  try {
    const data = await adminApi.departments({ page: 1, page_size: 200 })
    departments.value = listOf(data)
  } catch (err) {
    departments.value = []
  }
}

function openCreate() {
  Object.assign(form, { id: null, code: '', name: '', dept_id: null, status: 'active', start_date: null, end_date: null })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    code: row.code,
    name: row.name,
    dept_id: row.dept_id,
    status: row.status || 'active',
    start_date: row.start_date || null,
    end_date: row.end_date || null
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
    const payload = {
      code: form.code,
      name: form.name,
      dept_id: form.dept_id,
      status: form.status,
      start_date: form.start_date,
      end_date: form.end_date
    }
    if (form.id) {
      await adminApi.updateProject(form.id, payload)
      ElMessage.success('已保存')
    } else {
      await adminApi.createProject(payload)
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

async function searchUsers(keyword) {
  try {
    const data = await adminApi.users({ keyword: keyword || undefined, page: 1, page_size: 50 })
    userOptions.value = listOf(data)
  } catch (err) {
    userOptions.value = []
  }
}

async function loadMembers() {
  if (!activeProject.value) return
  memberLoading.value = true
  try {
    const data = await adminApi.members(activeProject.value.id)
    members.value = listOf(data, 'members')
  } catch (err) {
    members.value = []
  } finally {
    memberLoading.value = false
  }
}

function openMembers(row) {
  activeProject.value = row
  newMember.user_id = null
  newMember.is_pm = false
  memberVisible.value = true
  loadMembers()
  searchUsers('')
}

async function addMember() {
  if (!newMember.user_id) {
    ElMessage.warning('请选择要添加的用户')
    return
  }
  try {
    await adminApi.addMember(activeProject.value.id, {
      user_id: newMember.user_id,
      is_pm: newMember.is_pm
    })
    ElMessage.success('已添加成员')
    newMember.user_id = null
    newMember.is_pm = false
    loadMembers()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function setPm(row) {
  const userId = memberUserId(row)
  if (!userId) return
  try {
    await adminApi.setPm(activeProject.value.id, userId, { is_pm: true })
    ElMessage.success('已设为主 PM')
    loadMembers()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function removeMember(row) {
  const userId = memberUserId(row)
  if (!userId) return
  try {
    await ElMessageBox.confirm('确认将该成员移出项目？移出后无法申请本项目物料。', '移除成员', { type: 'warning' })
  } catch (err) {
    return
  }
  try {
    await adminApi.removeMember(activeProject.value.id, userId)
    ElMessage.success('已移除')
    loadMembers()
  } catch (err) {
    /* 拦截器提示 */
  }
}

onMounted(() => {
  loadDepartments()
  load()
})
</script>

