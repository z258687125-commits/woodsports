<template>
  <div class="header-row">
    <el-icon class="toggle-btn" @click="$emit('toggle')" :size="20">
      <Fold v-if="!isCollapsed" /><Expand v-else />
    </el-icon>
    <el-breadcrumb separator="/">
      <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item v-if="route.meta.title">{{ route.meta.title }}</el-breadcrumb-item>
    </el-breadcrumb>
    <div class="spacer" />
    <el-dropdown>
      <span class="user-info">
        {{ auth.user?.nickname || auth.user?.username || '管理员' }}
        <el-icon><ArrowDown /></el-icon>
      </span>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item @click="auth.logout()">退出登录</el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

defineProps<{ isCollapsed?: boolean }>()
defineEmits<{ toggle: [] }>()
const route = useRoute()
const auth = useAuthStore()
</script>

<style scoped>
.header-row { display: flex; align-items: center; width: 100%; gap: 12px; }
.toggle-btn { cursor: pointer; }
.spacer { flex: 1; }
.user-info { cursor: pointer; display: flex; align-items: center; gap: 4px; color: #333; }
</style>
