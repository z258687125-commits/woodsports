<template>
  <div class="page">
    <div class="page-header">
      <h2>订单管理</h2>
      <div class="filters">
        <el-select v-model="filterVenue" placeholder="筛选场馆" clearable style="width:160px" @change="fetchList">
          <el-option v-for="v in venues" :key="v.id" :label="v.name" :value="v.id" />
        </el-select>
        <el-select v-model="filterStatus" placeholder="筛选状态" clearable style="width:120px;margin-left:8px" @change="fetchList">
          <el-option label="待支付" value="pending" />
          <el-option label="已支付" value="paid" />
          <el-option label="已取消" value="cancelled" />
          <el-option label="已完成" value="completed" />
        </el-select>
      </div>
    </div>

    <el-table :data="list" stripe v-loading="loading">
      <el-table-column prop="orderNo" label="订单号" width="170" />
      <el-table-column label="用户" width="100">
        <template #default="{ row }">{{ row.user?.nickname || '-' }}</template>
      </el-table-column>
      <el-table-column label="场地" width="120">
        <template #default="{ row }">{{ row.court?.name || '-' }}</template>
      </el-table-column>
      <el-table-column label="日期" width="110">
        <template #default="{ row }">{{ row.bookingDate }}</template>
      </el-table-column>
      <el-table-column label="时段" width="100">
        <template #default="{ row }">{{ row.startTime }}-{{ row.endTime }}</template>
      </el-table-column>
      <el-table-column label="金额" width="80">
        <template #default="{ row }">¥{{ row.totalAmount }}</template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="statusMap[row.status]?.type" size="small">{{ statusMap[row.status]?.label }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="160">
        <template #default="{ row }">{{ new Date(row.createdAt).toLocaleString() }}</template>
      </el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending' || row.status === 'paid'" size="small" type="danger" @click="handleCancel(row)">取消</el-button>
          <span v-else style="color:#999">-</span>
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
import { getAllOrders, cancelOrder } from '@/api/booking'
import { getVenues } from '@/api/venue'
import { ElMessage, ElMessageBox } from 'element-plus'

const list = ref<any[]>([])
const venues = ref<any[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const filterVenue = ref<number | null>(null)
const filterStatus = ref<string | null>(null)

const statusMap: any = {
  pending: { type: 'warning', label: '待付' },
  paid: { type: 'success', label: '已付' },
  cancelled: { type: 'info', label: '已取消' },
  completed: { type: 'success', label: '已完成' },
  refunded: { type: 'info', label: '已退款' },
}

async function fetchList() {
  loading.value = true
  try {
    const params: any = { page: page.value, pageSize: pageSize.value }
    if (filterVenue.value) params.venueId = filterVenue.value
    const res = await getAllOrders(params)
    let orders = res.data.list
    if (filterStatus.value) orders = orders.filter((o: any) => o.status === filterStatus.value)
    list.value = orders
    total.value = res.data.total
  } finally { loading.value = false }
}

async function handleCancel(row: any) {
  try {
    await ElMessageBox.confirm('确认取消订单 ' + row.orderNo + '？', '提示')
    await cancelOrder(row.id, '管理员取消')
    ElMessage.success('已取消')
    fetchList()
  } catch {}
}

onMounted(async () => {
  const res = await getVenues()
  venues.value = res.data
  fetchList()
})
</script>

<style scoped>
.page { max-width: 1400px; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-header h2 { font-size: 20px; }
.filters { display: flex; align-items: center; }
.pagination { margin-top: 16px; display: flex; justify-content: flex-end; }
</style>
