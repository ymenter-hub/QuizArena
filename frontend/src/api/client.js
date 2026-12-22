import { API_URL } from './config.js'

const DEFAULT_TIMEOUT_MS = 15000
const SKIP_AUTH_PATHS = new Set(['/auth/login/', '/auth/register/', '/auth/refresh/'])

export class ApiError extends Error {
  constructor({ code, detail, errors = null, status = 0 }) {
    super(detail)
    this.name = 'ApiError'
    this.code = code
    this.detail = detail
    this.errors = errors
    this.status = status
  }
}

let authHandlers = {
  getTokens: () => null,
  onTokenRefreshed: () => {},
  onAuthFailure: () => {},
}

let refreshPromise = null

export function configureApiAuth(handlers) {
  authHandlers = { ...authHandlers, ...handlers }
}

function buildUrl(path) {
  const base = API_URL.replace(/\/$/, '')
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${base}${normalizedPath}`
}

async function performFetch(path, options = {}) {
  const {
    method = 'GET',
    body,
    headers = {},
    skipAuth = false,
    accessToken = null,
    timeoutMs = DEFAULT_TIMEOUT_MS,
  } = options

  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs)

  const isFormData = body instanceof FormData
  const requestHeaders = { ...headers }

  if (body !== undefined && !isFormData && !requestHeaders['Content-Type']) {
    requestHeaders['Content-Type'] = 'application/json'
  }

  if (!skipAuth && accessToken) {
    requestHeaders.Authorization = `Bearer ${accessToken}`
  }

  try {
    const response = await fetch(buildUrl(path), {
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
      signal: controller.signal,
    })

    if (response.status === 204) {
      return null
    }

    const contentType = response.headers.get('content-type') || ''
    const isJson = contentType.includes('application/json')
    const data = isJson ? await response.json().catch(() => null) : null

    if (!response.ok) {
      throw new ApiError({
        code: data?.code || 'unknown_error',
        detail: data?.detail || `Request failed with status ${response.status}.`,
        errors: data?.errors || null,
        status: response.status,
      })
    }

    return data
  } catch (err) {
    if (err instanceof ApiError) {
      throw err
    }
    if (err.name === 'AbortError') {
      throw new ApiError({
        code: 'timeout',
        detail: 'The request timed out. Please try again.',
        status: 0,
      })
    }
    throw new ApiError({
      code: 'network_error',
      detail: 'Unable to reach the server. Check your connection.',
      status: 0,
    })
  } finally {
    clearTimeout(timeoutId)
  }
}

async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise

  refreshPromise = (async () => {
    const tokens = authHandlers.getTokens()
    if (!tokens?.refresh) {
      authHandlers.onAuthFailure()
      return null
    }

    try {
      const data = await performFetch('/auth/refresh/', {
        method: 'POST',
        body: { refresh: tokens.refresh },
        skipAuth: true,
      })
      authHandlers.onTokenRefreshed(data.access)
      return data.access
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        authHandlers.onAuthFailure()
        return null
      }
      throw err
    } finally {
      refreshPromise = null
    }
  })()

  return refreshPromise
}

export async function apiRequest(path, options = {}) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const pathWithoutQuery = normalizedPath.split('?')[0]
  const skipAuth = options.skipAuth ?? SKIP_AUTH_PATHS.has(pathWithoutQuery)
  const tokens = authHandlers.getTokens()

  try {
    return await performFetch(normalizedPath, {
      ...options,
      skipAuth,
      accessToken: tokens?.access || null,
    })
  } catch (err) {
    if (skipAuth || !(err instanceof ApiError) || err.status !== 401) {
      throw err
    }

    const newAccess = await refreshAccessToken()
    if (!newAccess) {
      throw err
    }

    return performFetch(normalizedPath, {
      ...options,
      skipAuth: false,
      accessToken: newAccess,
    })
  }
}
