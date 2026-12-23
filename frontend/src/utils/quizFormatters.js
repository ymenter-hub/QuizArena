export const DIFFICULTY_ORDER = ['EASY', 'MEDIUM', 'HARD']

export function formatDuration(seconds) {
  if (typeof seconds !== 'number' || Number.isNaN(seconds) || seconds < 0) {
    return '—'
  }

  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remainingSeconds = seconds % 60

  const parts = []
  if (hours > 0) parts.push(`${hours} h`)
  if (minutes > 0) parts.push(`${minutes} min`)
  if (remainingSeconds > 0 || parts.length === 0) parts.push(`${remainingSeconds} s`)

  return parts.join(' ')
}

export function formatDateTime(isoString) {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString()
}

export function formatScore(score, maxScore) {
  if (score === null || score === undefined || score === '') {
    return '—'
  }
  if (maxScore !== null && maxScore !== undefined && maxScore !== '') {
    return `${score} / ${maxScore}`
  }
  return String(score)
}

export function getStartAttemptState(quiz, attempts = []) {
  const inProgressAttempt = attempts.find((attempt) => attempt.status === 'IN_PROGRESS') || null

  if (inProgressAttempt) {
    return {
      action: 'resume',
      disabled: false,
      label: 'Resume attempt',
      inProgressAttempt,
      reason: 'You have an attempt in progress. Clicking resume continues the same timer.',
    }
  }

  if (quiz.status !== 'PUBLISHED') {
    return {
      action: 'closed',
      disabled: true,
      label: 'Quiz closed',
      inProgressAttempt: null,
      reason: 'This quiz is closed and no longer accepts new attempts.',
    }
  }

  const attemptsUsed = quiz.my_attempts_used ?? 0
  if (attemptsUsed >= quiz.max_attempts) {
    return {
      action: 'maxed',
      disabled: true,
      label: 'No attempts left',
      inProgressAttempt: null,
      reason: 'You have used all allowed attempts for this quiz.',
    }
  }

  return {
    action: 'start',
    disabled: false,
    label: 'Start attempt',
    inProgressAttempt: null,
    reason: '',
  }
}
