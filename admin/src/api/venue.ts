import request from './request'

export function getVenues() {
  return request.get('/venues')
}

export function getVenue(id: number) {
  return request.get(`/venues/${id}`)
}

export function createVenue(data: any) {
  return request.post('/venues', data)
}

export function updateVenue(id: number, data: any) {
  return request.put(`/venues/${id}`, data)
}

export function deleteVenue(id: number) {
  return request.delete(`/venues/${id}`)
}
