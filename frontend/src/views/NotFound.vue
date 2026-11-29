<template>
  <div class="simple-page">
    <el-result icon="info" title="404" sub-title="页面不存在或已被移除。">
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
