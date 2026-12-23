const USERNAME_PATTERN = /^[\w.@+-]+$/
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const DIGITS_ONLY_PATTERN = /^\d+$/

export function getHomeRoute(role) {
  if (role === 'TEACHER') return '/teacher'
  if (role === 'STUDENT') return '/quizzes'
  return '/'
}

export function getSafeRedirectPath(role, fromPath) {
  if (typeof fromPath !== 'string' || !fromPath.startsWith('/')) {
    return getHomeRoute(role)
  }

  if (role === 'TEACHER') {
    if (fromPath === '/teacher' || fromPath.startsWith('/teacher/')) {
      return fromPath
    }
    return '/teacher'
  }

  if (role === 'STUDENT') {
    const isStudentPath =
      fromPath === '/quizzes' ||
      fromPath.startsWith('/quizzes/') ||
      fromPath.startsWith('/attempts/') ||
      fromPath === '/my-attempts'
    return isStudentPath ? fromPath : '/quizzes'
  }

  return '/'
}

export function validateLoginForm({ username, password }) {
  const errors = {}

  if (!username.trim()) {
    errors.username = 'Username is required.'
  }
  if (!password) {
    errors.password = 'Password is required.'
  }

  return errors
}

export function validateRegisterForm({ username, email, password, role, inviteCode }) {
  const errors = {}
  const cleanUsername = username.trim()
  const cleanEmail = email.trim()

  if (!cleanUsername) {
    errors.username = 'Username is required.'
  } else if (cleanUsername.length > 150) {
    errors.username = 'Username must be 150 characters or fewer.'
  } else if (!USERNAME_PATTERN.test(cleanUsername)) {
    errors.username = 'Use only letters, digits, and @/./+/-/_ characters.'
  }

  if (!cleanEmail) {
    errors.email = 'Email is required.'
  } else if (!EMAIL_PATTERN.test(cleanEmail)) {
    errors.email = 'Enter a valid email address.'
  }

  if (!password) {
    errors.password = 'Password is required.'
  } else if (password.length < 8) {
    errors.password = 'Password must be at least 8 characters long.'
  } else if (DIGITS_ONLY_PATTERN.test(password)) {
    errors.password = 'Password cannot be entirely numeric.'
  } else if (cleanUsername && password.toLowerCase() === cleanUsername.toLowerCase()) {
    errors.password = 'Password cannot be the same as your username.'
  }

  if (role !== 'STUDENT' && role !== 'TEACHER') {
    errors.role = 'Please select a valid role.'
  }

  if (role === 'TEACHER' && !inviteCode.trim()) {
    errors.inviteCode = 'Teacher invite code is required.'
  }

  return errors
}

export function mapRegisterApiError(err) {
  const fieldErrors = {}

  if (err?.code === 'invalid_invite_code') {
    fieldErrors.inviteCode = err.detail || 'Invalid teacher invite code.'
    return { fieldErrors, formError: '' }
  }

  if (err?.code === 'validation_error' && err.errors && typeof err.errors === 'object') {
    const fieldMap = {
      username: 'username',
      email: 'email',
      password: 'password',
      role: 'role',
      invite_code: 'inviteCode',
    }

    for (const [apiKey, messages] of Object.entries(err.errors)) {
      const formKey = fieldMap[apiKey]
      if (formKey && Array.isArray(messages) && messages.length > 0) {
        fieldErrors[formKey] = messages[0]
      }
    }

    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors, formError: '' }
    }
  }

  return {
    fieldErrors,
    formError: err?.detail || 'Registration failed. Please try again.',
  }
}
