import { useCallback, useEffect, useMemo, useReducer, useRef } from 'react'
import { getMe, loginUser, registerUser } from '../api/auth.js'
import { ApiError, configureApiAuth } from '../api/client.js'
import { clearTokens, loadTokens, saveTokens } from '../utils/tokenStorage.js'
import { AuthContext } from './authContext.js'

function createInitialState() {
  const tokens = loadTokens()
  return {
    user: null,
    tokens,
    isInitializing: Boolean(tokens),
    isLoading: false,
    error: null,
  }
}

function authReducer(state, action) {
  switch (action.type) {
    case 'INIT_SUCCESS':
      return {
        ...state,
        user: action.payload,
        isInitializing: false,
        error: null,
      }
    case 'INIT_ERROR':
      return {
        ...state,
        isInitializing: false,
        error: action.payload,
      }
    case 'AUTH_START':
      return {
        ...state,
        isLoading: true,
        error: null,
      }
    case 'LOGIN_SUCCESS':
      return {
        ...state,
        user: action.payload.user,
        tokens: action.payload.tokens,
        isLoading: false,
        isInitializing: false,
        error: null,
      }
    case 'REGISTER_SUCCESS':
      return {
        ...state,
        isLoading: false,
        error: null,
      }
    case 'AUTH_ERROR':
      return {
        ...state,
        isLoading: false,
        error: action.payload,
      }
    case 'TOKEN_REFRESHED':
      return {
        ...state,
        tokens: state.tokens ? { ...state.tokens, access: action.payload } : state.tokens,
      }
    case 'LOGOUT':
      return {
        user: null,
        tokens: null,
        isInitializing: false,
        isLoading: false,
        error: null,
      }
    case 'CLEAR_ERROR':
      return {
        ...state,
        error: null,
      }
    default:
      return state
  }
}

export function AuthProvider({ children }) {
  const [state, dispatch] = useReducer(authReducer, undefined, createInitialState)
  const tokensRef = useRef(state.tokens)

  useEffect(() => {
    configureApiAuth({
      getTokens: () => tokensRef.current,
      onTokenRefreshed: (access) => {
        if (!tokensRef.current?.refresh) return
        const nextTokens = { ...tokensRef.current, access }
        tokensRef.current = nextTokens
        saveTokens(nextTokens)
        dispatch({ type: 'TOKEN_REFRESHED', payload: access })
      },
      onAuthFailure: () => {
        tokensRef.current = null
        clearTokens()
        dispatch({ type: 'LOGOUT' })
      },
    })

    if (!tokensRef.current?.access) {
      return
    }

    let active = true
    getMe()
      .then((user) => {
        if (active) {
          dispatch({ type: 'INIT_SUCCESS', payload: user })
        }
      })
      .catch((err) => {
        if (!active) return
        if (err instanceof ApiError && err.status === 401) {
          dispatch({ type: 'LOGOUT' })
          return
        }
        dispatch({ type: 'INIT_ERROR', payload: err })
      })

    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (credentials) => {
    dispatch({ type: 'AUTH_START' })
    try {
      const data = await loginUser(credentials)
      const tokens = { access: data.access, refresh: data.refresh }
      tokensRef.current = tokens
      saveTokens(tokens)
      dispatch({ type: 'LOGIN_SUCCESS', payload: { user: data.user, tokens } })
      return data.user
    } catch (err) {
      dispatch({ type: 'AUTH_ERROR', payload: err })
      throw err
    }
  }, [])

  const register = useCallback(async (details) => {
    dispatch({ type: 'AUTH_START' })
    try {
      const user = await registerUser(details)
      dispatch({ type: 'REGISTER_SUCCESS' })
      return user
    } catch (err) {
      dispatch({ type: 'AUTH_ERROR', payload: err })
      throw err
    }
  }, [])

  const logout = useCallback(() => {
    tokensRef.current = null
    clearTokens()
    dispatch({ type: 'LOGOUT' })
  }, [])

  const clearError = useCallback(() => {
    dispatch({ type: 'CLEAR_ERROR' })
  }, [])

  const value = useMemo(
    () => ({
      user: state.user,
      tokens: state.tokens,
      isAuthenticated: Boolean(state.user && state.tokens?.access),
      isInitializing: state.isInitializing,
      isLoading: state.isLoading,
      error: state.error,
      login,
      register,
      logout,
      clearError,
    }),
    [state, login, register, logout, clearError],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
