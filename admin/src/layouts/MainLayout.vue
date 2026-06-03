<template>
  <el-container class="main-layout">
    <el-aside :width="isCollapse ? '64px' : '220px'" class="aside">
      <AppSidebar :is-collapse="isCollapse" />
    </el-aside>
    <el-container>
      <el-header class="header">
        <AppHeader @toggle="isCollapse = !isCollapse" />
      </el-header>
      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import AppSidebar from '@/components/AppSidebar.vue'
import AppHeader from '@/components/AppHeader.vue'

const isCollapse = ref(false)
</script>

<style scoped>
.main-layout { height: 100vh; }
.aside { background: #1d1e2c; overflow: hidden; transition: width 0.3s; }
.header { background: #fff; border-bottom: 1px solid #ebeef5; display: flex; align-items: center; padding: 0 20px; height: 56px; }
.main-content { background: #f5f7fa; min-height: calc(100vh - 56px); padding: 20px; overflow-y: auto; }
</style>
