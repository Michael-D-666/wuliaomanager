import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useMetaStore } from '@/stores/meta'

const ALL = ['employee', 'pm', 'admin']
const PM_OR_ADMIN = ['pm', 'admin']
const ADMIN_ONLY = ['admin']
// 个人看板只对借料人（员工）与管理员开放；PM 看的是项目成员看板
const EMPLOYEE_OR_ADMIN = ['employee', 'admin']

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { public: true, title: '登录' }
  },
  {
    path: '/',
    component: () => import('@/layout/AppLayout.vue'),
    children: [
      {
        path: '',
        redirect: () => {
          const auth = useAuthStore()
          return auth.homePath
        }
      },
      {
        path: 'dashboard/members',
        name: 'dashboard-members',
        component: () => import('@/views/DashboardMembers.vue'),
        meta: { title: '项目成员看板', roles: PM_OR_ADMIN, group: '看板' }
      },
      {
        path: 'dashboard/personal',
        name: 'dashboard-personal',
        component: () => import('@/views/DashboardPersonal.vue'),
        meta: { title: '个人看板', roles: EMPLOYEE_OR_ADMIN, group: '看板' }
      },
      {
        path: 'dashboard/project',
        name: 'dashboard-project',
        component: () => import('@/views/DashboardProject.vue'),
        meta: { title: '项目看板', roles: PM_OR_ADMIN, group: '看板' }
      },
      {
        path: 'dashboard/global',
        name: 'dashboard-global',
        component: () => import('@/views/DashboardGlobal.vue'),
        meta: { title: '总看板', roles: ADMIN_ONLY, group: '看板' }
      },
      {
        path: 'requests',
        name: 'requests',
        component: () => import('@/views/RequestList.vue'),
        meta: { title: '借料申请', roles: ALL, group: '借还' }
      },
      {
        path: 'requests/new',
        name: 'request-new',
        component: () => import('@/views/RequestNew.vue'),
        meta: { title: '新建借料申请', roles: ALL, group: '借还' }
      },
      {
        path: 'requests/:id',
        name: 'request-detail',
        component: () => import('@/views/RequestDetail.vue'),
        meta: { title: '单据详情', roles: ALL, group: '借还' }
      },
      {
        path: 'borrowings',
        name: 'my-borrowings',
        component: () => import('@/views/MyBorrowings.vue'),
        meta: { title: '我的借用', roles: ALL, group: '借还' }
      },
      {
        path: 'todos',
        name: 'todo-center',
        component: () => import('@/views/TodoCenter.vue'),
        meta: { title: '待办中心', roles: PM_OR_ADMIN, group: '借还' }
      },
      {
        path: 'bom',
        name: 'project-bom',
        component: () => import('@/views/ProjectBom.vue'),
        meta: { title: '项目物料清单', roles: PM_OR_ADMIN, group: '库存' }
      },
      {
        path: 'stock',
        name: 'stock',
        component: () => import('@/views/StockView.vue'),
        meta: { title: '库存查询', roles: ALL, group: '库存' }
      },
      {
        path: 'inbound',
        name: 'inbound',
        component: () => import('@/views/InboundList.vue'),
        meta: { title: '入库单', roles: PM_OR_ADMIN, group: '库存' }
      },
      {
        path: 'txns',
        name: 'txns',
        component: () => import('@/views/TxnList.vue'),
        meta: { title: '库存流水', roles: ALL, group: '库存' }
      },
      {
        path: 'adjustments',
        name: 'adjustments',
        component: () => import('@/views/AdjustmentList.vue'),
        meta: { title: '调整单', roles: PM_OR_ADMIN, group: '库存' }
      },
      {
        path: 'reports',
        name: 'reports',
        component: () => import('@/views/ReportView.vue'),
        meta: { title: '报表中心', roles: PM_OR_ADMIN, group: '报表' }
      },
      {
        path: 'notifications',
        name: 'notifications',
        component: () => import('@/views/Notifications.vue'),
        meta: { title: '消息通知', roles: ALL, group: '系统' }
      },
      {
        path: 'admin/users',
        name: 'admin-users',
        component: () => import('@/views/AdminUsers.vue'),
        meta: { title: '用户管理', roles: ADMIN_ONLY, group: '管理' }
      },
      {
        path: 'admin/departments',
        name: 'admin-departments',
        component: () => import('@/views/AdminDepartments.vue'),
        meta: { title: '部门管理', roles: ADMIN_ONLY, group: '管理' }
      },
      {
        path: 'admin/projects',
        name: 'admin-projects',
        component: () => import('@/views/AdminProjects.vue'),
        meta: { title: '项目管理', roles: ADMIN_ONLY, group: '管理' }
      },
      {
        path: 'admin/params',
        name: 'admin-params',
        component: () => import('@/views/AdminParams.vue'),
        meta: { title: '系统参数', roles: ADMIN_ONLY, group: '管理' }
      },
      {
        path: 'admin/logs',
        name: 'admin-logs',
        component: () => import('@/views/AdminLogs.vue'),
        meta: { title: '操作日志', roles: ADMIN_ONLY, group: '管理' }
      }
    ]
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/Forbidden.vue'),
    meta: { public: true, title: '无权限' }
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFound.vue'),
    meta: { public: true, title: '页面不存在' }
  }
]

const router = createRouter({
  history: createWebHistory('/'),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.meta && to.meta.public) {
    if (to.path === '/login' && auth.token && auth.user) {
      return auth.homePath
    }
    return true
  }
  if (!auth.token) {
    return { path: '/login', query: to.fullPath === '/' ? {} : { redirect: to.fullPath } }
  }
  try {
    await auth.ensure()
  } catch (err) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  const meta = useMetaStore()
  if (!meta.loaded) {
    try {
      await meta.ensure()
    } catch (err) {
      /* 元数据失败不阻塞页面，页面自行提示 */
    }
  }
  const roles = to.meta && to.meta.roles
  if (roles && roles.length && !auth.hasRole(roles)) {
    return { path: '/403', query: { from: to.fullPath } }
  }
  return true
})

router.afterEach((to) => {
  const title = (to.meta && to.meta.title) || ''
  document.title = title ? `${title} · 物料管理系统` : '物料管理系统'
})

export default router
