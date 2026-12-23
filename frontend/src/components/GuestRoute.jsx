import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from '../hooks/useAuth.js'
import { getSafeRedirectPath } from '../utils/authValidation.js'

export default function GuestRoute() {
  const { user, isAuthenticated, isInitializing } = useAuth()
  const location = useLocation()

  if (isInitializing) {
    return (
      <div className="mx-auto max-w-md py-16 text-center text-sm text-slate-600">Loading...</div>
    )
  }

  if (isAuthenticated) {
    const target = getSafeRedirectPath(user.role, location.state?.from?.pathname)
    return <Navigate to={target} replace />
  }

  return <Outlet />
}
