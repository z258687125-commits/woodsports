<template>
  <div class="page">
    <div class="page-header">
      <h2>用户管理</h2>
    </div>

    <el-table :data="list" stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="username" label="用户名" width="120" />
      <el-table-column prop="nickname" label="昵称" width="120" />
      <el-table-column label="角色" width="100">
        <template #default="{ row }">
          <el-tag :type="roleMap[row.role]?.type" size="small">{{ roleMap[row.role]?.label }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="phone" label="手机号" width="130" />
      <el-table-column label="积分" width="70">
        <template #default="{ row }">{{ row.points }}</template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.enabled ? 'success' : 'danger'" size="small">{{ row.enabled ? '正常' : '禁用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="注册时间" width="160">
        <template #default="{ row }">{{ new Date(row.createdAt).toLocaleString() }}</template>
      </el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button size="small" :type="row.enabled ? 'warning' : 'success'" @click="handleToggle(row)">
            {{ row.enabled ? '禁用' : '启用' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="pagination">
      <el-pagination
        v-model:current-page="page" :page-size="pageSize" :total="total"
        layout="total, prev, pager, next" @current-change="fetchList"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { getUsers, toggleUserStatus } from '@/api/user'
import { ElMessage, ElMessageBox } from 'element-plus'

const list = ref<any[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)

const roleMap: any = {
  super_admin: { type: 'danger', label: '超级管理员' },
  admin: { type: 'warning', label: '管理员' },
  staff: { type: 'info', label: '员工' },
  coach: { type: '', label: '教练' },
  member: { type: 'success', label: '会员' },
}

async function fetchList() {
  loading.value = true
  try {
    const res = await getUsers(page.value, pageSize.value)
    list.value = res.data.list
    total.value = res.data.total
  } finally { loading.value = false }
}

async function handleToggle(row: any) {
  try {
    await ElMessageBox.confirm('确认' + (row.enabled ? '禁用' : '启用') + '该用户？', '提示')
    await toggleUserStatus(row.id)
    ElMessage.success('操作成功')
    fetchList()
  } catch {}
}

onMounted(fetchList)
</script>

<style scoped>
.page { max-width: 1400px; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-header h2 { font-size: 20px; }
.pagination { margin-top: 16px; display: flex; justify-content: flex-end; }
</style>
