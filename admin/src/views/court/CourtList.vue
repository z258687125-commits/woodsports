<template>
  <div class="page">
    <div class="page-header">
      <div>
        <el-button @click="$router.push('/venues')" :icon="ArrowLeft" text>返回场馆</el-button>
        <h2>{{ venueName }} - 场地管理</h2>
      </div>
      <el-button type="primary" @click="openForm()">新建场地</el-button>
    </div>

    <el-table :data="list" stripe v-loading="loading" row-key="id">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="name" label="场地名称" width="140" />
      <el-table-column label="类型" width="110">
        <template #default="{ row }">{{ typeLabel(row.courtType) }}</template>
      </el-table-column>
      <el-table-column prop="capacity" label="容量" width="70" />
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'available' ? 'success' : 'info'" size="small">
            {{ row.status === 'available' ? '可用' : '关闭' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="价格规则" min-width="200">
        <template #default="{ row }">
          <el-tag v-for="(p, i) in (row.pricings || []).slice(0, 3)" :key="i" size="small" style="margin-right:4px">
            {{ weekLabel(p.dayOfWeek) }} ¥{{ p.price }}
          </el-tag>
          <span v-if="(row.pricings || []).length > 3" style="color:#999;font-size:12px">
            +{{ row.pricings.length - 3 }}条
          </span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="240" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="primary" @click="openForm(row)">编辑</el-button>
          <el-button size="small" type="warning" @click="openPricing(row)">价格</el-button>
          <el-button size="small" type="danger" @click="handleDelete(row)">关闭</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 场地表单 -->
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑场地' : '新建场地'" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.courtType">
            <el-option v-for="t in courtTypes" :key="t.value" :label="t.label" :value="t.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="容量"><el-input-number v-model="form.capacity" :min="1" :max="100" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave" :loading="saving">保存</el-button>
      </template>
    </el-dialog>

    <!-- 价格设置 -->
    <el-dialog v-model="pricingVisible" title="价格设置" width="760px">
      <el-table :data="pricingList" stripe size="small">
        <el-table-column label="星期" width="80">
          <template #default="{ row }">{{ weekLabel(row.dayOfWeek) }}</template>
        </el-table-column>
        <el-table-column label="开始时间" width="120">
          <template #default="{ $index }">
            <el-input v-model="pricingList[$index].startTime" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="结束时间" width="120">
          <template #default="{ $index }">
            <el-input v-model="pricingList[$index].endTime" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="标准价(元/h)" width="140">
          <template #default="{ $index }">
            <el-input-number v-model="pricingList[$index].price" :min="0" size="small" controls-position="right" />
          </template>
        </el-table-column>
        <el-table-column label="会员价(元/h)" width="140">
          <template #default="{ $index }">
            <el-input-number v-model="pricingList[$index].memberPrice" :min="0" size="small" controls-position="right" />
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="pricingVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSavePricing" :loading="saving">保存价格</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowLeft } from '@element-plus/icons-vue'
import { getVenue } from '@/api/venue'
import { getCourts, createCourt, updateCourt, deleteCourt, setPricing } from '@/api/court'
import { ElMessage, ElMessageBox } from 'element-plus'

const route = useRoute()
const venueId = Number(route.params.id)
const venueName = ref('')
const list = ref<any[]>([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const pricingVisible = ref(false)
const editingId = ref(0)
const pricingCourtId = ref(0)
const form = reactive({ name: '', courtType: 'basketball', capacity: 10 })
const pricingList = ref<any[]>([])

const courtTypes = [
  { label: '篮球', value: 'basketball' }, { label: '羽毛球', value: 'badminton' },
  { label: '乒乓球', value: 'table_tennis' }, { label: '网球', value: 'tennis' },
  { label: '排球', value: 'volleyball' }, { label: '足球', value: 'football' },
  { label: '游泳', value: 'swimming' }, { label: '其他', value: 'other' },
]
const weekLabel = (d: number) => ['日', '一', '二', '三', '四', '五', '六'][d]
const typeLabel = (t: string) => courtTypes.find(c => c.value === t)?.label || t

async function fetchList() {
  loading.value = true
  try {
    const v = await getVenue(venueId)
    venueName.value = v.data.name
    const res = await getCourts(venueId)
    list.value = res.data
  } finally { loading.value = false }
}

function openForm(row?: any) {
  if (row) {
    editingId.value = row.id
    Object.assign(form, { name: row.name, courtType: row.courtType, capacity: row.capacity })
  } else {
    editingId.value = 0
    Object.assign(form, { name: '', courtType: 'basketball', capacity: 10 })
  }
  dialogVisible.value = true
}

async function handleSave() {
  saving.value = true
  try {
    if (editingId.value) {
      await updateCourt(venueId, editingId.value, { ...form })
    } else {
      await createCourt(venueId, { ...form })
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    fetchList()
  } finally { saving.value = false }
}

async function handleDelete(row: any) {
  try {
    await ElMessageBox.confirm('确认关闭该场地？', '提示')
    await deleteCourt(venueId, row.id)
    ElMessage.success('已关闭')
    fetchList()
  } catch {}
}

function openPricing(row: any) {
  pricingCourtId.value = row.id
  const days = []
  for (let i = 0; i < 7; i++) {
    const exist = (row.pricings || []).find((p: any) => p.dayOfWeek === i)
    days.push(exist ? { ...exist } : { dayOfWeek: i, startTime: '08:00', endTime: '22:00', price: 0, memberPrice: 0, isHoliday: false })
  }
  pricingList.value = days
  pricingVisible.value = true
}

async function handleSavePricing() {
  saving.value = true
  try {
    await setPricing(venueId, pricingCourtId.value, pricingList.value)
    ElMessage.success('价格已更新')
    pricingVisible.value = false
    fetchList()
  } finally { saving.value = false }
}

onMounted(fetchList)
</script>

<style scoped>
.page { max-width: 1400px; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.page-header h2 { font-size: 20px; margin-top: 4px; }
</style>
