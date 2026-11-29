<template>
  <div ref="layoutEl" class="layout">
    <!-- 透明毛玻璃背景：三层不同模糊半径的光晕，滚动时按不同速率位移 = 视差 -->
    <div class="app-bg" aria-hidden="true">
      <span class="app-bg__layer app-bg__layer--a"></span>
      <span class="app-bg__layer app-bg__layer--b"></span>
      <span class="app-bg__layer app-bg__layer--c"></span>
    </div>
    <aside class="sidebar" :class="{ collapsed }">
      <div class="brand">
        <div class="logo">物</div>
        <span v-if="!collapsed">物料管理系统</span>
      </div>
      <div class="sidebar-scroll">
        <el-menu
          :default-active="activeMenu"
          :collapse="collapsed"
          :collapse-transition="false"
          router
          unique-opened
        >
          <template v-for="group in menus" :key="group.title">
            <el-sub-menu v-if="group.children.length" :index="group.title">
              <template #title>
                <el-icon><component :is="group.icon" /></el-icon>
                <span>{{ group.title }}</span>
              </template>
              <el-menu-item v-for="item in group.children" :key="item.path" :index="item.path">
                <el-icon><component :is="item.icon" /></el-icon>
                <template #title>{{ item.title }}</template>
              </el-menu-item>
            </el-sub-menu>
          </template>
        </el-menu>
      </div>
    </aside>

    <div class="main">
      <header ref="topbarEl" class="topbar">
        <span class="icon-btn" @click="toggleCollapse">
          <el-icon><component :is="collapsed ? 'Expand' : 'Fold'" /></el-icon>
        </span>
        <span class="page-title">{{ pageTitle }}</span>
        <span v-if="asOfText" class="as-of">数据截至 {{ asOfText }}</span>
        <div class="right">
          <el-tooltip content="刷新基础数据" placement="bottom">
            <span class="icon-btn" @click="refreshMeta">
              <el-icon><Refresh /></el-icon>
            </span>
          </el-tooltip>
          <el-tooltip :content="isDark ? '切换到浅色' : '切换到深色'" placement="bottom">
            <span class="icon-btn" @click="toggleTheme">
              <el-icon><component :is="isDark ? 'Sunny' : 'Moon'" /></el-icon>
            </span>
          </el-tooltip>
          <el-badge :value="unread" :hidden="!unread" :max="99">
            <span class="icon-btn" @click="openNotifications">
              <el-icon><Bell /></el-icon>
            </span>
          </el-badge>
          <el-dropdown trigger="click" @command="onUserCommand">
            <span class="user-trigger">
              <el-avatar :size="26" style="background: var(--mm-primary)">
                {{ avatarText }}
              </el-avatar>
              <span class="user-name">{{ auth.displayName }}</span>
              <el-tag size="small" type="info" effect="plain">{{ auth.roleLabel }}</el-tag>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="password">
                  <el-icon><Lock /></el-icon> 修改密码
                </el-dropdown-item>
                <el-dropdown-item command="notifications">
                  <el-icon><Bell /></el-icon> 消息通知
                </el-dropdown-item>
                <el-dropdown-item command="logout" divided>
                  <el-icon><SwitchButton /></el-icon> 退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
        <span class="scroll-progress" aria-hidden="true"></span>
      </header>

      <main ref="contentEl" class="content">
        <router-view v-slot="{ Component }">
          <transition name="page-fade" mode="out-in">
            <component :is="Component" class="mm-enter" />
          </transition>
        </router-view>
      </main>
    </div>

    <el-drawer v-model="drawer" title="消息通知" size="420px" :with-header="true">
      <div class="drawer-toolbar">
        <el-switch v-model="unreadOnly" active-text="只看未读" @change="loadNotifications" />
        <el-button size="small" :disabled="!unread" @click="markAll">全部已读</el-button>
      </div>
      <div v-loading="notifyLoading">
        <el-empty v-if="!notifications.length" description="暂无消息" :image-size="80" />
        <div v-for="item in notifications" :key="item.id" class="notify-item" :class="{ unread: !item.is_read }">
          <div class="notify-head">
            <span class="notify-title">{{ item.title }}</span>
            <el-tag v-if="!item.is_read" size="small" type="warning">未读</el-tag>
          </div>
          <div class="notify-content">{{ item.content || '—' }}</div>
          <div class="notify-foot">
            <span class="muted">{{ fmtDateTime(item.created_at) }}</span>
            <span>
              <el-link v-if="item.link" type="primary" :underline="false" @click="gotoLink(item)">查看</el-link>
              <el-link v-if="!item.is_read" type="primary" :underline="false" style="margin-left: 10px" @click="markRead(item)">标记已读</el-link>
            </span>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="drawer = false">关闭</el-button>
        <el-button type="primary" @click="goNotifications">查看全部</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="pwdVisible" title="修改密码" width="420px">
      <el-form :model="pwdForm" label-width="82px">
        <el-form-item label="原密码" required>
          <el-input v-model="pwdForm.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码" required>
          <el-input v-model="pwdForm.new_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="确认密码" required>
          <el-input v-model="pwdForm.confirm" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwdVisible = false">取消</el-button>
        <el-button type="primary" :loading="pwdSaving" @click="savePassword">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { authApi, notificationApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useMetaStore } from '@/stores/meta'
import { fmtDateTime, listOf } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const meta = useMetaStore()

const collapsed = ref(localStorage.getItem('mm_sidebar_collapsed') === '1')
const isDark = ref(document.documentElement.classList.contains('dark'))
const drawer = ref(false)
const notifications = ref([])
const notifyLoading = ref(false)
const unreadOnly = ref(true)
const unread = ref(0)
const pwdVisible = ref(false)
const pwdSaving = ref(false)
const pwdForm = reactive({ old_password: '', new_password: '', confirm: '' })
let pollTimer = null

const pageTitle = computed(() => (route.meta && route.meta.title) || '物料管理系统')
const asOfText = computed(() => (meta.asOf ? fmtDateTime(meta.asOf) : ''))
const avatarText = computed(() => (auth.displayName || '?').slice(0, 1))

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/requests')) return '/requests'
  if (path.startsWith('/admin/')) return path
  return path
})

const ALL_MENUS = [
  {
    title: '看板',
    icon: 'Odometer',
    children: [
      // PM 的首页是「人」而不只是「数」：先看项目里谁手里押着物料
      { path: '/dashboard/members', title: '项目成员看板', icon: 'UserFilled', roles: ['pm', 'admin'] },
      { path: '/dashboard/project', title: '项目看板', icon: 'DataBoard', roles: ['pm', 'admin'] },
      { path: '/dashboard/global', title: '总看板', icon: 'TrendCharts', roles: ['admin'] },
      // 个人看板只给真正借料的员工（管理员保留以便排查）
      { path: '/dashboard/personal', title: '个人看板', icon: 'HomeFilled', roles: ['employee', 'admin'] }
    ]
  },
  {
    title: '借还业务',
    icon: 'Tickets',
    children: [
      { path: '/requests', title: '借料申请', icon: 'Document', roles: ['employee', 'pm', 'admin'] },
      { path: '/todos', title: '待办中心', icon: 'Finished', roles: ['pm', 'admin'] },
      { path: '/borrowings', title: '我的借用', icon: 'Box', roles: ['employee', 'pm', 'admin'] }
    ]
  },
  {
    title: '库存管理',
    icon: 'Files',
    children: [
      { path: '/bom', title: '项目物料清单', icon: 'Notebook', roles: ['pm', 'admin'] },
      { path: '/stock', title: '库存查询', icon: 'Search', roles: ['employee', 'pm', 'admin'] },
      { path: '/inbound', title: '入库单', icon: 'Download', roles: ['pm', 'admin'] },
      { path: '/txns', title: '库存流水', icon: 'List', roles: ['employee', 'pm', 'admin'] },
      { path: '/adjustments', title: '调整单', icon: 'SetUp', roles: ['pm', 'admin'] }
    ]
  },
  {
    title: '报表',
    icon: 'DataAnalysis',
    children: [{ path: '/reports', title: '报表中心', icon: 'DataLine', roles: ['pm', 'admin'] }]
  },
  {
    title: '系统',
    icon: 'Setting',
    children: [
      { path: '/notifications', title: '消息通知', icon: 'Bell', roles: ['employee', 'pm', 'admin'] },
      { path: '/admin/users', title: '用户管理', icon: 'User', roles: ['admin'] },
      { path: '/admin/departments', title: '部门管理', icon: 'OfficeBuilding', roles: ['admin'] },
      { path: '/admin/projects', title: '项目管理', icon: 'Folder', roles: ['admin'] },
      { path: '/admin/params', title: '系统参数', icon: 'Tools', roles: ['admin'] },
      { path: '/admin/logs', title: '操作日志', icon: 'DocumentCopy', roles: ['admin'] }
    ]
  }
]

const menus = computed(() =>
  ALL_MENUS.map((group) => ({
    ...group,
    children: group.children.filter((item) => item.roles.some((role) => auth.roles.includes(role)))
  })).filter((group) => group.children.length)
)

function toggleCollapse() {
  collapsed.value = !collapsed.value
  localStorage.setItem('mm_sidebar_collapsed', collapsed.value ? '1' : '0')
}

function toggleTheme() {
  isDark.value = !isDark.value
  // 颜色交叉过渡：只在切换瞬间挂类，避免影响常态动画性能
  const root = document.documentElement
  root.classList.add('mm-theme-anim')
  root.classList.toggle('dark', isDark.value)
  localStorage.setItem('mm_theme', isDark.value ? 'dark' : 'light')
  window.setTimeout(() => root.classList.remove('mm-theme-anim'), 320)
}

/* ---------- 视差滚动 + 吸顶导航状态 ---------- */
const layoutEl = ref(null)
const topbarEl = ref(null)
const contentEl = ref(null)
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
let scrollRaf = 0

function applyScrollState() {
  scrollRaf = 0
  const box = contentEl.value
  const layout = layoutEl.value
  if (!layout) return

  // 桌面端滚动发生在 .content 内；窄屏改为文档滚动，两者都要覆盖
  const isWindowScroll = !box || box.scrollHeight <= box.clientHeight + 1
  const y = isWindowScroll ? window.scrollY : box.scrollTop
  const max = isWindowScroll
    ? document.documentElement.scrollHeight - window.innerHeight
    : box.scrollHeight - box.clientHeight

  const progress = max > 0 ? Math.min(1, Math.max(0, y / max)) : 0
  layout.style.setProperty('--mm-scroll', progress.toFixed(4))
  topbarEl.value?.classList.toggle('is-scrolled', y > 8)

  // 三层按不同速率位移：约 0.16 / -0.10 / 0.05，产生纵深
  if (!reducedMotion.matches) {
    layout.style.setProperty('--plx-a', (y * 0.16).toFixed(2))
    layout.style.setProperty('--plx-b', (y * -0.1).toFixed(2))
    layout.style.setProperty('--plx-c', (y * 0.05).toFixed(2))
  }
}

function onScroll() {
  if (scrollRaf) return
  scrollRaf = window.requestAnimationFrame(applyScrollState)
}

async function refreshMeta() {
  try {
    await meta.ensure(true)
    ElMessage.success('基础数据已刷新')
    await loadUnread()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function loadUnread() {
  try {
    unread.value = await notificationApi.unreadCount()
  } catch (err) {
    unread.value = 0
  }
}

async function loadNotifications() {
  notifyLoading.value = true
  try {
    const data = await notificationApi.list({ unread_only: unreadOnly.value ? 1 : 0, page: 1, page_size: 30 })
    notifications.value = listOf(data)
  } catch (err) {
    notifications.value = []
  } finally {
    notifyLoading.value = false
  }
}

async function openNotifications() {
  drawer.value = true
  await loadNotifications()
}

async function markRead(item) {
  try {
    await notificationApi.markRead(item.id)
    item.is_read = true
    await loadUnread()
  } catch (err) {
    /* 拦截器提示 */
  }
}

async function markAll() {
  try {
    await notificationApi.markAllRead()
    ElMessage.success('已全部标记为已读')
    await loadNotifications()
    await loadUnread()
  } catch (err) {
    /* 拦截器提示 */
  }
}

function gotoLink(item) {
  if (!item.link) return
  drawer.value = false
  router.push(item.link)
}

function goNotifications() {
  drawer.value = false
  router.push('/notifications')
}

function onUserCommand(command) {
  if (command === 'password') {
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    pwdForm.confirm = ''
    pwdVisible.value = true
  } else if (command === 'notifications') {
    openNotifications()
  } else if (command === 'logout') {
    ElMessageBox.confirm('确认退出登录？', '退出登录', { type: 'warning' })
      .then(async () => {
        await auth.logout()
        router.replace('/login')
      })
      .catch(() => {})
  }
}

async function savePassword() {
  if (!pwdForm.old_password || !pwdForm.new_password || !pwdForm.confirm) {
    ElMessage.warning('请完整填写原密码、新密码与确认密码')
    return
  }
  if (pwdForm.new_password.length < 6) {
    ElMessage.warning('新密码长度至少 6 位')
    return
  }
  if (pwdForm.new_password !== pwdForm.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  pwdSaving.value = true
  try {
    await authApi.changePassword({
      old_password: pwdForm.old_password,
      new_password: pwdForm.new_password
    })
    ElMessage.success('密码已修改')
    pwdVisible.value = false
  } catch (err) {
    /* 拦截器提示 */
  } finally {
    pwdSaving.value = false
  }
}
 
 onMounted(() => {
  loadUnread()
  pollTimer = setInterval(loadUnread, 60000)
  contentEl.value?.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onScroll, { passive: true })
  window.addEventListener('resize', syncNarrow)
  applyScrollState()
  syncNarrow()
})

onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer)
  contentEl.value?.removeEventListener('scroll', onScroll)
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onScroll)
  window.removeEventListener('resize', syncNarrow)
  if (scrollRaf) window.cancelAnimationFrame(scrollRaf)
})

/* 窄屏自动收成图标栏：>900px 时恢复展开（用户手动的折叠状态在 localStorage 里保留） */
function syncNarrow() {
  const narrow = window.matchMedia('(max-width: 900px)').matches
  if (narrow === collapsed.value) return
  collapsed.value = narrow
}
</script>

<style scoped>
.user-name {
  font-size: 13px;
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.drawer-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.notify-item {
  border-bottom: 1px solid var(--mm-border);
  padding: 10px 2px;
}
.notify-item.unread {
  background: var(--mm-primary-soft);
  border-radius: 6px;
  padding: 10px 8px;
}
.notify-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
}
.notify-title {
  font-weight: 600;
  font-size: 13px;
}
.notify-content {
  font-size: 12px;
  color: var(--mm-text-sub);
  margin: 5px 0 6px;
  white-space: pre-wrap;
}
.notify-foot {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
}
</style>
