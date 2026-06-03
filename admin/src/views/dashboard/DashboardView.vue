<template>
  <div class="dashboard">
    <h2 class="page-title">数据看板</h2>
    <el-row :gutter="20" class="stat-row">
      <el-col :span="6" v-for="s in stats" :key="s.label">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-icon" :style="{ background: s.color }">{{ s.icon }}</div>
          <div class="stat-info">
            <div class="stat-label">{{ s.label }}</div>
            <div class="stat-value">{{ s.value }}</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" style="margin-top: 20px">
      <el-col :span="16">
        <el-card shadow="hover">
          <template #header><span>最近订单</span></template>
          <el-table :data="recentOrders" stripe size="small">
            <el-table-column prop="orderNo" label="订单号" width="160" />
            <el-table-column label="场地" width="120">
              <template #default="{ row }">{{ row.court?.name || '-' }}</template>
            </el-table-column>
            <el-table-column label="日期" width="110">
              <template #default="{ row }">{{ row.bookingDate }}</template>
            </el-table-column>
            <el-table-column label="时段" width="100">
              <template #default="{ row }">{{ row.startTime }}-{{ row.endTime }}</template>
            </el-table-column>
            <el-table-column prop="totalAmount" label="金额" width="80">
              <template #default="{ row }">¥{{ row.totalAmount }}</template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="80">
              <template #default="{ row }">
                <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover" style="height: 100%">
          <template #header><span>快速操作</span></template>
          <el-button type="primary" style="width:100%;margin-bottom:12px" @click="$router.push('/venues')">🏟️ 管理场馆</el-button>
          <el-button type="success" style="width:100%;margin-bottom:12px" @click="$router.push('/bookings')">📋 查看订单</el-button>
          <el-button style="width:100%" @click="$router.push('/users')">👥 用户管理</el-button>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { getVenues } from '@/api/venue'
import { getAllOrders } from '@/api/booking'
import { getUsers } from '@/api/user'

const stats = ref([
  { label: '场馆总数', value: 0, icon: '🏟️', color: '#409eff' },
  { label: '场地总数', value: 0, icon: '🏀', color: '#67c23a' },
  { label: '今日订单', value: 0, icon: '📋', color: '#e6a23c' },
  { label: '用户总数', value: 0, icon: '👥', color: '#f56c6c' },
])

const recentOrders = ref<any[]>([])

const statusType = (s: string) => {
  const map: any = { pending: 'warning', paid: 'success', cancelled: 'info', completed: 'success' }
  return map[s] || 'info'
}
const statusLabel = (s: string) => {
  const map: any = { pending: '待付', paid: '已付', cancelled: '已取消', completed: '已完成' }
  return map[s] || s
}

onMounted(async () => {
  try {
    const [venuesRes, ordersRes, usersRes] = await Promise.all([
      getVenues(),
      getAllOrders({ page: 1, pageSize: 100 }),
      getUsers(1, 1),
    ])
    stats.value[0].value = venuesRes.data.length

    // Count courts from all venues
    let courtCount = 0
    for (const v of venuesRes.data) {
      try {
        const { getCourts } = await import('@/api/court')
        const courts = await getCourts(v.id)
        courtCount += courts.data.length
      } catch {}
    }
    stats.value[1].value = courtCount
    stats.value[3].value = usersRes.data.total

    const allOrders = ordersRes.data.list
    const today = new Date().toISOString().slice(0, 10)
    stats.value[2].value = allOrders.filter((o: any) => o.bookingDate === today).length
    recentOrders.value = allOrders.slice(0, 10)
  } catch {}
})
</script>

<style scoped>
.dashboard { max-width: 1400px; }
.page-title { font-size: 20px; margin-bottom: 20px; color: #333; }
.stat-card { display: flex; align-items: center; gap: 16px; }
.stat-card :deep(.el-card__body) { display: flex; align-items: center; gap: 16px; width: 100%; }
.stat-icon { width: 48px; height: 48px; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 24px; color: #fff; flex-shrink: 0; }
.stat-label { color: #999; font-size: 13px; }
.stat-value { font-size: 28px; font-weight: bold; color: #333; }
</style>
