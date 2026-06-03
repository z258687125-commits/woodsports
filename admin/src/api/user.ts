import request from './request'

export function getUsers(page = 1, pageSize = 20) {
  return request.get('/users', { params: { page, pageSize } })
}

export function getUser(id: number) {
  return request.get(`/users/${id}`)
}

export function updateUser(id: number, data: any) {
  return request.put(`/users/${id}`, data)
}

export function toggleUserStatus(id: number) {
  return request.patch(`/users/${id}/toggle`)
}
