import { apiRequest } from './client.js'

export function registerUser({ username, email, password, role, inviteCode }) {
  const payload = { username, email, password, role }
  if (role === 'TEACHER' && inviteCode !== undefined) {
    payload.invite_code = inviteCode
  }
  return apiRequest('/auth/register/', {
    method: 'POST',
    body: payload,
    skipAuth: true,
  })
}

export function loginUser({ username, password }) {
  return apiRequest('/auth/login/', {
    method: 'POST',
    body: { username, password },
    skipAuth: true,
  })
}

export function getMe() {
  return apiRequest('/auth/me/')
}
