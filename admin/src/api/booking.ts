import request from './request'

export function getSlots(venueId: number, date: string) {
  return request.get('/bookings/slots', { params: { venueId, date } })
}

export function createBooking(data: any) {
  return request.post('/bookings', data)
}

export function getMyOrders(page = 1, pageSize = 20) {
  return request.get('/bookings/my', { params: { page, pageSize } })
}

export function getAllOrders(params: any) {
  return request.get('/bookings/all', { params })
}

export function cancelOrder(id: number, reason?: string) {
  return request.post(`/bookings/${id}/cancel`, { reason })
}
