import { Link, NavLink, useNavigate } from 'react-router'
import { useAuth } from '../hooks/useAuth.js'
import { getHomeRoute } from '../utils/authValidation.js'

function navLinkClass({ isActive }) {
  const base = 'rounded-md px-3 py-1.5 text-sm font-medium transition-colors'
  return isActive
    ? `${base} bg-indigo-50 text-indigo-700`
    : `${base} text-slate-600 hover:bg-slate-100 hover:text-slate-900`
}

export default function Navbar() {
  const { user, isAuthenticated, isInitializing, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const brandTarget = isAuthenticated ? getHomeRoute(user.role) : '/'

  return (
    <header className="border-b border-slate-200 bg-white">
      <nav className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
        <Link to={brandTarget} className="text-lg font-bold tracking-tight text-indigo-600">
          QuizArena
        </Link>

        <div className="flex items-center gap-2">
          {isInitializing ? (
            <span className="text-sm text-slate-500">Checking session...</span>
          ) : !isAuthenticated ? (
            <>
              <NavLink to="/login" className={navLinkClass}>
                Login
              </NavLink>
              <NavLink
                to="/register"
                className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
              >
                Register
              </NavLink>
            </>
          ) : (
            <>
              {user.role === 'TEACHER' && (
                <>
                  <NavLink to="/teacher" end className={navLinkClass}>
                    My Quizzes
                  </NavLink>
                  <NavLink to="/teacher/quizzes/new" className={navLinkClass}>
                    New Quiz
                  </NavLink>
                </>
              )}

              {user.role === 'STUDENT' && (
                <>
                  <NavLink to="/quizzes" end className={navLinkClass}>
                    Quizzes
                  </NavLink>
                  <NavLink to="/my-attempts" className={navLinkClass}>
                    My Attempts
                  </NavLink>
                </>
              )}

              <span className="ml-2 hidden items-center gap-2 border-l border-slate-200 pl-3 text-sm text-slate-700 sm:flex">
                <span className="font-medium">{user.username}</span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
                  {user.role}
                </span>
              </span>

              <button
                type="button"
                onClick={handleLogout}
                className="ml-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Logout
              </button>
            </>
          )}
        </div>
      </nav>
    </header>
  )
}
