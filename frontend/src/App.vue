<script setup lang="ts">
import { useRoute } from 'vue-router'
import { Reading, ChatDotRound, Setting } from '@element-plus/icons-vue'
import { useBooksStore } from '@/stores/books'

const route = useRoute()
const activeMenu = route.path
const store = useBooksStore()
const aiPath = computed(() => (store.currentBookId ? `/book/${store.currentBookId}/ai` : ''))
</script>

<template>
  <el-container class="app-shell">
    <el-aside width="200px" class="sidebar">
      <div class="logo">Plot Lens</div>
      <el-menu :default-active="activeMenu" router>
        <el-menu-item index="/">
          <el-icon><Reading /></el-icon>
          <span>书库</span>
        </el-menu-item>
        <el-menu-item :index="aiPath" :disabled="!aiPath">
          <el-icon><ChatDotRound /></el-icon>
          <span>AI 助手</span>
        </el-menu-item>
        <el-menu-item index="/settings">
          <el-icon><Setting /></el-icon>
          <span>设置</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<style scoped>
.app-shell {
  height: 100vh;
}
.sidebar {
  border-right: 1px solid var(--el-border-color);
}
.logo {
  padding: 20px 16px;
  font-size: 18px;
  font-weight: 700;
}
.main {
  padding: 16px;
  overflow: auto;
}
</style>
