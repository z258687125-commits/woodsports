<template>
  <div class="page">
    <div class="page-header">
      <h2>场馆管理</h2>
      <el-button type="primary" @click="openForm()">新建场馆</el-button>
    </div>
    <el-table :data="list" stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="name" label="场馆名称" min-width="150" />
      <el-table-column prop="address" label="地址" min-width="200" />
      <el-table-column prop="phone" label="电话" width="130" />
      <el-table-column label="营业时间" width="160">
        <template #default="{ row }">{{ row.openTime || '-' }} ~ {{ row.closeTime || '-' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '禁用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="240" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="$router.push('/venues/' + row.id + '/courts')">场地</el-button>
          <el-button size="small" type="primary" @click="openForm(row)">编辑</el-button>
          <el-button size="small" :type="row.enabled ? 'warning' : 'success'" @click="handleToggle(row)">
            {{ row.enabled ? '禁用' : '启用' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑场馆' : '新建场馆'" width="520px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="地址"><el-input v-model="form.address" /></el-form-item>
        <el-form-item label="电话"><el-input v-model="form.phone" /></el-form-item>
        <el-form-item label="营业开始"><el-input v-model="form.openTime" placeholder="08:00" /></el-form-item>
        <el-form-item label="营业结束"><el-input v-model="form.closeTime" placeholder="22:00" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave" :loading="saving">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { getVenues, createVenue, updateVenue, deleteVenue } from '@/api/venue'
import { ElMessage, ElMessageBox } from 'element-plus'

const list = ref<any[]>([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingId = ref(0)
const form = reactive({ name: '', address: '', phone: '', openTime: '', closeTime: '', description: '' })

async function fetchList() {
  loading.value = true
  try {
    const res = await getVenues()
    list.value = res.data
  } finally { loading.value = false }
}

function openForm(row?: any) {
  if (row) {
    editingId.value = row.id
    Object.assign(form, row)
  } else {
    editingId.value = 0
    Object.assign(form, { name: '', address: '', phone: '', openTime: '', closeTime: '', description: '' })
  }
  dialogVisible.value = true
}

async function handleSave() {
  saving.value = true
  try {
    if (editingId.value) {
      await updateVenue(editingId.value, { ...form })
      ElMessage.success('更新成功')
    } else {
      await createVenue({ ...form })
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    fetchList()
  } finally { saving.value = false }
}

async function handleToggle(row: any) {
  try {
    await ElMessageBox.confirm('确认' + (row.enabled ? '禁用' : '启用') + '该场馆？', '提示')
    await deleteVenue(row.id)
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
</style>
