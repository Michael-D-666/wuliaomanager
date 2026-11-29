<template>
  <div class="simple-page">
    <el-result icon="warning" title="403" sub-title="你没有访问该页面的权限，请联系管理员或切换到有权限的账号。">
      <template #extra>
        <el-button type="primary" @click="goHome">返回首页</el-button>
      </template>
    </el-result>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

function goHome() {
  router.replace(auth.token ? auth.homePath : '/login')
}
</script>

<style scoped>
.simple-page {
  padding: 60px 20px;
}
</style>
