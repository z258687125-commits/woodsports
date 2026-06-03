import request from './request'

export function getCourts(venueId: number) {
  return request.get(`/venues/${venueId}/courts`)
}

export function getCourt(venueId: number, id: number) {
  return request.get(`/venues/${venueId}/courts/${id}`)
}

export function createCourt(venueId: number, data: any) {
  return request.post(`/venues/${venueId}/courts`, data)
}

export function updateCourt(venueId: number, id: number, data: any) {
  return request.put(`/venues/${venueId}/courts/${id}`, data)
}

export function deleteCourt(venueId: number, id: number) {
  return request.delete(`/venues/${venueId}/courts/${id}`)
}

export function setPricing(venueId: number, courtId: number, data: any) {
  return request.post(`/venues/${venueId}/courts/${courtId}/pricing`, data)
}

export function getPricings(venueId: number, courtId: number) {
  return request.get(`/venues/${venueId}/courts/${courtId}/pricing`)
}
