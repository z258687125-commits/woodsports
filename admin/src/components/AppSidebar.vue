<template>
  <div class="sidebar">
    <div class="logo">
      <span v-if="!isCollapse">🏟️ WoodSport</span>
      <span v-else>🏟️</span>
    </div>
    <el-menu
      :default-active="route.path"
      :collapse="isCollapse"
      background-color="#1d1e2c"
      text-color="#aeb3c2"
      active-text-color="#fff"
      router
    >
      <el-menu-item index="/dashboard">
        <el-icon><Odometer /></el-icon>
        <span>数据看板</span>
      </el-menu-item>
      <el-menu-item index="/venues">
        <el-icon><OfficeBuilding /></el-icon>
        <span>场馆管理</span>
      </el-menu-item>
      <el-menu-item index="/bookings">
        <el-icon><Document /></el-icon>
        <span>订单管理</span>
      </el-menu-item>
      <el-menu-item index="/users">
        <el-icon><User /></el-icon>
        <span>用户管理</span>
      </el-menu-item>
    </el-menu>
  </div>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
defineProps<{ isCollapse: boolean }>()
const route = useRoute()
</script>

<style scoped>
.sidebar { height: 100%; display: flex; flex-direction: column; }
.logo { height: 56px; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 18px; font-weight: bold; border-bottom: 1px solid rgba(255,255,255,0.1); white-space: nowrap; }
.el-menu { border-right: none; }
</style>
