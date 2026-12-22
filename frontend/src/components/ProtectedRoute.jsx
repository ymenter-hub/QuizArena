import { Link, Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from '../hooks/useAuth.js'
import { getHomeRoute } from '../utils/authValidation.js'

export default function ProtectedRoute({ allowedRoles }) {
  const { user, tokens, isAuthenticated, isInitializing, error, logout } = useAuth()
  const location = useLocation()

  if (isInitializing) {
    return (
      <div className="mx-auto max-w-md py-16 text-center text-sm text-slate-600">
        Checking your session...
      </div>
    )
  }

  if (!isAuthenticated && tokens && error) {
    return (
      <div className="mx-auto my-12 max-w-md rounded-lg border border-red-200 bg-red-50 p-6 text-center">
        <h1 className="text-lg font-semibold text-red-900">Could not verify your session</h1>
        <p className="mt-2 text-sm text-red-700">{error.detail}</p>
        <div className="mt-4 flex justify-center gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-800"
          >
            Retry
          </button>
          <button
            type="button"
            onClick={logout}
            className="rounded-md border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100"
          >
            Logout
          </button>
        </div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="mx-auto my-12 max-w-md rounded-lg border border-amber-200 bg-amber-50 p-6 text-center">
        <h1 className="text-lg font-semibold text-amber-900">Access denied</h1>
        <p className="mt-2 text-sm text-amber-800">
          Your account ({user.role}) does not have permission to view this page.
        </p>
        <Link
          to={getHomeRoute(user.role)}
          className="mt-4 inline-block rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Go to my dashboard
        </Link>
      </div>
    )
  }

  return <Outlet />
}
