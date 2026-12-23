import { apiRequest } from './client.js'

export function listQuizzes({ status = '', page = 1 } = {}) {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  if (page > 1) params.set('page', String(page))
  const query = params.toString()
  return apiRequest(query ? `/quizzes/?${query}` : '/quizzes/')
}

export function getQuiz(quizId) {
  return apiRequest(`/quizzes/${quizId}/`)
}
