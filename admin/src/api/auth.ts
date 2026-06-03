import request from './request'

export function login(username: string, password: string) {
  return request.post('/auth/login', { username, password })
}

export function getProfile() {
  return request.get('/auth/profile')
}
