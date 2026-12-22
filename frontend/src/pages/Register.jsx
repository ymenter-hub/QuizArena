import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAuth } from '../hooks/useAuth.js'
import { mapRegisterApiError, validateRegisterForm } from '../utils/authValidation.js'

export default function Register() {
  const { register, isLoading } = useAuth()
  const navigate = useNavigate()

  const [form, setForm] = useState({
    username: '',
    email: '',
    password: '',
    role: 'STUDENT',
    inviteCode: '',
  })
  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')

  const handleChange = (field, value) => {
    setForm((prev) => ({
      ...prev,
      [field]: value,
      ...(field === 'role' && value !== 'TEACHER' ? { inviteCode: '' } : {}),
    }))

    if (fieldErrors[field] || (field === 'role' && fieldErrors.inviteCode)) {
      setFieldErrors((prev) => ({
        ...prev,
        [field]: '',
        ...(field === 'role' ? { inviteCode: '' } : {}),
      }))
    }

    if (formError) {
      setFormError('')
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setFormError('')

    const errors = validateRegisterForm(form)
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      return
    }

    setFieldErrors({})

    try {
      const createdUser = await register({
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
        role: form.role,
        inviteCode: form.role === 'TEACHER' ? form.inviteCode.trim() : undefined,
      })

      navigate('/login', {
        replace: true,
        state: { registered: true, username: createdUser.username },
      })
    } catch (err) {
      const mapped = mapRegisterApiError(err)
      setFieldErrors(mapped.fieldErrors)
      setFormError(mapped.formError)
    }
  }

  return (
    <section className="mx-auto max-w-md py-12">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-slate-900">Create an account</h1>
        <p className="mt-1 text-sm text-slate-600">Join QuizArena as a student or teacher.</p>

        {formError && (
          <div
            role="alert"
            className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
          <div>
            <label htmlFor="register-username" className="block text-sm font-medium text-slate-700">
              Username
            </label>
            <input
              id="register-username"
              name="username"
              type="text"
              autoComplete="username"
              value={form.username}
              onChange={(e) => handleChange('username', e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.username && (
              <p className="mt-1 text-xs text-red-600">{fieldErrors.username}</p>
            )}
          </div>

          <div>
            <label htmlFor="register-email" className="block text-sm font-medium text-slate-700">
              Email
            </label>
            <input
              id="register-email"
              name="email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={(e) => handleChange('email', e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.email && <p className="mt-1 text-xs text-red-600">{fieldErrors.email}</p>}
          </div>

          <div>
            <label htmlFor="register-password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <input
              id="register-password"
              name="password"
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => handleChange('password', e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.password ? (
              <p className="mt-1 text-xs text-red-600">{fieldErrors.password}</p>
            ) : (
              <p className="mt-1 text-xs text-slate-500">
                At least 8 characters, not entirely numeric.
              </p>
            )}
          </div>

          <div>
            <label htmlFor="register-role" className="block text-sm font-medium text-slate-700">
              Role
            </label>
            <select
              id="register-role"
              name="role"
              value={form.role}
              onChange={(e) => handleChange('role', e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            >
              <option value="STUDENT">Student</option>
              <option value="TEACHER">Teacher</option>
            </select>
            {fieldErrors.role && <p className="mt-1 text-xs text-red-600">{fieldErrors.role}</p>}
          </div>

          {form.role === 'TEACHER' && (
            <div>
              <label
                htmlFor="register-invite-code"
                className="block text-sm font-medium text-slate-700"
              >
                Teacher invite code
              </label>
              <input
                id="register-invite-code"
                name="inviteCode"
                type="password"
                autoComplete="off"
                value={form.inviteCode}
                onChange={(e) => handleChange('inviteCode', e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
              />
              {fieldErrors.inviteCode && (
                <p className="mt-1 text-xs text-red-600">{fieldErrors.inviteCode}</p>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoading ? 'Creating account...' : 'Create account'}
          </button>
        </form>

        <p className="mt-4 text-center text-sm text-slate-600">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-indigo-600 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </section>
  )
}
