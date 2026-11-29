<template>
  <div class="mm-page">
    <PageHeader title="用户管理" subtitle="账号、角色、部门与启用状态">
      <template #actions>
        <el-button type="primary" @click="openCreate">新建用户</el-button>
      </template>
    </PageHeader>

    <div class="card">
      <div class="filter-bar">
        <el-input v-model="filters.keyword" placeholder="账号 / 姓名" clearable style="width: 200px" @keyup.enter="reload" @clear="reload" />
        <el-button type="primary" @click="reload">查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" size="small" style="margin-top: 12px">
        <el-table-column prop="username" label="账号" width="140" />
        <el-table-column prop="name" label="姓名" width="120" />
        <el-table-column prop="dept_name" label="部门" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.dept_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="角色" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.role === 'admin' ? 'danger' : row.role === 'pm' ? 'primary' : 'info'">
              {{ row.role_label || roleLabel(row.role) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="email" label="邮箱" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ row.email || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.active ? 'success' : 'info'">{{ row.active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="warning" size="small" @click="resetPassword(row)">重置密码</el-button>
            <el-button link :type="row.active ? 'danger' : 'success'" size="small" @click="toggleActive(row)">
              {{ row.active ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无用户" :image-size="80" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑用户' : '新建用户'" width="560px" :close-on-click-modal="false">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" :disabled="Boolean(form.id)" maxlength="32" placeholder="登录账号" />
        </el-form-item>
        <el-form-item label="姓名" prop="name">
          <el-input v-model="form.name" maxlength="32" placeholder="真实姓名" />
        </el-form-item>
        <el-form-item v-if="!form.id" label="初始密码" prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-form-item label="部门">
          <el-select v-model="form.dept_id" clearable filterable style="width: 100%">
            <el-option v-for="item in departments" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role" style="width: 100%">
            <el-option label="普通员工" value="employee" />
            <el-option label="项目 PM" value="pm" />
            <el-option label="系统管理员" value="admin" />
          </el-select>
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="form.email" maxlength="64" placeholder="用于邮件通知（可选）" />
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
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { adminApi } from '@/api'
import { listOf, totalOf } from '@/utils/format'

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const departments = ref([])
const filters = reactive({ keyword: '' })

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref(null)
const form = reactive({
  id: null,
  username: '',
  name: '',
  password: '',
  dept_id: null,
  role: 'employee',
  email: '',
  active: true
})
const rules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  password: [
    {
      trigger: 'blur',
      validator: (rule, value, callback) => {
        if (form.id) return callback()
        if (!value) return callback(new Error('请输入初始密码'))
        if (value.length < 6) return callback(new Error('初始密码至少 6 位'))
        return callback()
      }
    }
  ],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}

function roleLabel(role) {
  return { employee: '普通员工', pm: '项目 PM', admin: '系统管理员' }[role] || role
}

async function load() {
  loading.value = true
  try {
    const data = await adminApi.users({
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

function reset() {
  filters.keyword = ''
  reload()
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
  Object.assign(form, {
    id: null,
    username: '',
    name: '',
    password: '',
    dept_id: null,
    role: 'employee',
    email: '',
    active: true
  })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    username: row.username,
    name: row.name,
    password: '',
    dept_id: row.dept_id,
    role: row.role,
    email: row.email || '',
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
    if (form.id) {
      await adminApi.updateUser(form.id, {
        name: form.name,
        dept_id: form.dept_id,
        role: form.role,
        email: form.email,
        active: form.active
      })
      ElMessage.success('已保存')
    } else {
      await adminApi.createUser({
        username: form.username,
        name: form.name,
        password: form.password,
        dept_id: form.dept_id,
        role: form.role,
        email: form.email,
        active: form.active
      })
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

async function resetPassword(row) {
  let password = ''
  try {
    const result = await ElMessageBox.prompt(`为 ${row.username} 设置新密码（至少 6 位）`, '重置密码', {
      confirmButtonText: '确认重置',
      cancelButtonText: '取消',
      inputType: 'password',
      inputValidator: (value) => (value && value.length >= 6 ? true : '密码至少 6 位')
    })
    password = result.value
  } catch (err) {
    return
  }
  try {
    await adminApi.resetPassword(row.id, { password, new_password: password })
    ElMessage.success('密码已重置')
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function toggleActive(row) {
  const action = row.active ? '停用' : '启用'
  try {
    await ElMessageBox.confirm(`确认${action}用户 ${row.username}？`, `${action}用户`, { type: 'warning' })
  } catch (err) {
    return
  }
  try {
    await adminApi.updateUser(row.id, { active: !row.active })
    ElMessage.success(`已${action}`)
    load()
  } catch (err) {
    /* 拦截器提示 */
  }
}

onMounted(() => {
  loadDepartments()
  load()
})
</script>
