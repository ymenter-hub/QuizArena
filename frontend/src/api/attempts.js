import { apiRequest } from './client.js'

export function startOrResumeAttempt(quizId) {
  return apiRequest(`/quizzes/${quizId}/attempts/`, {
    method: 'POST',
  })
}

export function listMyAttempts({ quiz, page = 1 } = {}) {
  const params = new URLSearchParams()
  if (quiz !== undefined && quiz !== null && quiz !== '') {
    params.set('quiz', String(quiz))
  }
  if (page > 1) params.set('page', String(page))
  const query = params.toString()
  return apiRequest(query ? `/attempts/?${query}` : '/attempts/')
}
