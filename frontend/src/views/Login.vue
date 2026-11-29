 <template>
   <div class="login-page">
     <div class="login-card">
       <div class="login-brand">
         <div class="brand-icon">
           <span class="icon-text">物</span>
         </div>
         <div>
           <div class="login-title">物料管理系统</div>
           <div class="login-subtitle">Material Management System</div>
         </div>
       </div>
       <div class="login-desc">
         笔记本组件借还管理 · 项目独立台账 · 借还全程留痕
       </div>
       <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent>
         <el-form-item prop="username" label="账号">
           <el-input 
             v-model="form.username" 
             size="large" 
             placeholder="请输入账号" 
             clearable
             prefix-icon="User"
           />
         </el-form-item>
         <el-form-item prop="password" label="密码">
           <el-input
             v-model="form.password"
             size="large"
             type="password"
             show-password
             placeholder="请输入密码"
             prefix-icon="Lock"
             @keyup.enter="submit"
           />
         </el-form-item>
         <el-button 
           type="primary" 
           size="large" 
           style="width: 100%; margin-top: 8px;" 
           :loading="loading" 
           @click="submit"
         >
           <span v-if="!loading">登录</span>
           <span v-else>登录中...</span>
         </el-button>
       </el-form>
       <div class="demo-accounts">
         <div class="demo-title">
           <el-icon><InfoFilled /></el-icon>
           <span>测试账号（点击可填充，密码规则：账号 + 123）</span>
         </div>
         <div class="demo-list">
           <div
             v-for="account in demoAccounts"
             :key="account.username"
             class="demo-item"
             @click="fill(account)"
           >
             <div class="demo-credentials">
               <span class="mono credential">{{ account.username }}</span>
               <span class="separator">/</span>
               <span class="mono credential">{{ account.password }}</span>
             </div>
             <span class="demo-role">{{ account.label }}</span>
           </div>
         </div>
       </div>
     </div>
   </div>
 </template>
 
 <script setup>
 import { reactive, ref } from 'vue'
 import { useRoute, useRouter } from 'vue-router'
 import { ElMessage } from 'element-plus'
 import { useAuthStore } from '@/stores/auth'
 import { useMetaStore } from '@/stores/meta'
 
 const router = useRouter()
 const route = useRoute()
 const auth = useAuthStore()
 const meta = useMetaStore()
 
 const formRef = ref(null)
 const loading = ref(false)
 const form = reactive({ username: '', password: '' })
 const rules = {
   username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
   password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
 }
 
 const demoAccounts = [
   { username: 'admin', password: 'admin123', label: '系统管理员' },
   { username: 'pm1', password: 'pm1123', label: '项目 PM（张伟）' },
   { username: 'emp1', password: 'emp1123', label: '普通员工（李强）' }
 ]
 
 function fill(account) {
   form.username = account.username
   form.password = account.password
 }
 
 async function submit() {
   try {
     await formRef.value.validate()
   } catch (err) {
     return
   }
   loading.value = true
   try {
     await auth.login({ username: form.username.trim(), password: form.password })
     try {
       await meta.ensure(true)
     } catch (err) {
       /* 元数据失败不阻塞登录 */
     }
     const redirect = route.query.redirect
     const target = typeof redirect === 'string' && redirect.startsWith('/') ? redirect : auth.homePath
     ElMessage.success(`欢迎，${auth.displayName}`)
     router.replace(target)
   } catch (err) {
     /* 拦截器已提示错误 */
   } finally {
     loading.value = false
   }
 }
 </script>
 
 <style scoped>
 .login-brand {
   display: flex;
   align-items: center;
   gap: 14px;
   margin-bottom: 8px;
 }
 
 .brand-icon {
   width: 48px;
   height: 48px;
   border-radius: 12px;
   background: linear-gradient(135deg, #5F86FF 0%, #4A73E6 100%);
   display: flex;
   align-items: center;
   justify-content: center;
   box-shadow: 0 4px 12px rgba(95, 134, 255, 0.3);
   flex-shrink: 0;
 }
 
 .icon-text {
   font-size: 24px;
   font-weight: 700;
   color: white;
 }
 
 .login-title {
   font-size: 22px;
   font-weight: 700;
   color: var(--mm-text);
   margin: 0;
   line-height: 1.2;
 }
 
 .login-subtitle {
   font-size: 12px;
   color: var(--mm-text-muted);
   margin-top: 2px;
   font-weight: 500;
   letter-spacing: 0.5px;
 }
 
 .login-desc {
   font-size: 13px;
   color: var(--mm-text-secondary);
   margin-bottom: 28px;
   line-height: 1.5;
 }
 
 .demo-accounts {
   margin-top: 24px;
   border-top: 1px solid var(--mm-border);
   padding-top: 16px;
 }
 
 .demo-title {
   display: flex;
   align-items: center;
   gap: 6px;
   font-size: 12px;
   color: var(--mm-text-secondary);
   margin-bottom: 12px;
   font-weight: 500;
 }
 
 .demo-list {
   display: flex;
   flex-direction: column;
   gap: 8px;
 }
 
 .demo-item {
   display: flex;
   align-items: center;
   justify-content: space-between;
   padding: 10px 12px;
   border-radius: 8px;
   background: var(--mm-bg-secondary);
   border: 1px solid var(--mm-border);
   cursor: pointer;
   transition: all 0.2s ease;
 }
 
 .demo-item:hover {
   background: var(--mm-primary-light);
   border-color: var(--mm-primary);
   transform: translateX(4px);
 }
 
 .demo-credentials {
   display: flex;
   align-items: center;
   gap: 8px;
 }
 
 .credential {
   font-size: 13px;
   font-weight: 600;
   color: var(--mm-primary);
 }
 
 .separator {
   color: var(--mm-text-muted);
   font-weight: 300;
 }
 
 .demo-role {
   font-size: 12px;
   color: var(--mm-text-secondary);
   font-weight: 500;
 }
 
 html.dark .login-desc {
   color: var(--mm-text-secondary);
 }
 
 html.dark .demo-item {
   background: rgba(15, 23, 42, 0.5);
 }
 
 html.dark .demo-item:hover {
   background: rgba(30, 58, 138, 0.3);
 }
 
 html.dark .brand-icon {
   background: linear-gradient(135deg, #A9C2FF 0%, #5F86FF 100%);
   box-shadow: 0 4px 12px rgba(169, 194, 255, 0.3);
 }
 </style>
