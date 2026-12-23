import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { listQuizzes } from '../api/quizzes.js'
import StatusBadge from '../components/StatusBadge.jsx'
import { formatDuration, formatScore } from '../utils/quizFormatters.js'

const STATUS_FILTERS = [
  { value: '', label: 'All' },
  { value: 'PUBLISHED', label: 'Open' },
  { value: 'CLOSED', label: 'Closed' },
]

export default function StudentQuizzes() {
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)
  const [reloadCount, setReloadCount] = useState(0)
  const requestKey = `${statusFilter}:${page}:${reloadCount}`

  const [state, setState] = useState({
    key: '',
    data: null,
    error: null,
  })

  useEffect(() => {
    let cancelled = false

    listQuizzes({ status: statusFilter, page })
      .then((data) => {
        if (!cancelled) {
          setState({ key: requestKey, data, error: null })
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setState({ key: requestKey, data: null, error })
        }
      })

    return () => {
      cancelled = true
    }
  }, [statusFilter, page, requestKey])

  const isLoading = state.key !== requestKey
  const { data, error } = state
  const quizzes = data?.results || []

  const handleFilterChange = (nextStatus) => {
    if (nextStatus === statusFilter) return
    setStatusFilter(nextStatus)
    setPage(1)
  }

  return (
    <section className="mx-auto max-w-5xl py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Quiz Catalog</h1>
          <p className="mt-1 text-sm text-slate-600">
            Browse available quizzes, check their rules, and start or resume an attempt.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {STATUS_FILTERS.map((filter) => {
            const active = statusFilter === filter.value
            return (
              <button
                key={filter.label}
                type="button"
                onClick={() => handleFilterChange(filter.value)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-indigo-600 text-white'
                    : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                }`}
              >
                {filter.label}
              </button>
            )
          })}
        </div>
      </div>

      {isLoading ? (
        <div className="mt-8 rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          Loading quizzes...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="mt-8 rounded-xl border border-red-200 bg-red-50 p-6 text-center"
        >
          <p className="text-sm font-medium text-red-800">
            {error.detail || 'Could not load quizzes.'}
          </p>
          <button
            type="button"
            onClick={() => setReloadCount((c) => c + 1)}
            className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-800"
          >
            Retry
          </button>
        </div>
      ) : quizzes.length === 0 ? (
        <div className="mt-8 rounded-xl border border-slate-200 bg-white p-8 text-center">
          <p className="text-sm font-medium text-slate-700">No quizzes found.</p>
          <p className="mt-1 text-xs text-slate-500">
            {statusFilter
              ? 'Try switching the status filter to see more quizzes.'
              : 'Published quizzes will appear here once a teacher opens one.'}
          </p>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            {quizzes.map((quiz) => (
              <article
                key={quiz.id}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <h2 className="text-lg font-semibold text-slate-900">{quiz.title}</h2>
                    <StatusBadge status={quiz.status} />
                  </div>

                  {quiz.description && (
                    <p className="mt-2 line-clamp-2 text-sm text-slate-600">{quiz.description}</p>
                  )}

                  <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-xs text-slate-600">
                    <div>
                      <dt className="text-slate-500">Duration</dt>
                      <dd className="font-medium text-slate-900">
                        {formatDuration(quiz.duration_seconds)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Questions</dt>
                      <dd className="font-medium text-slate-900">{quiz.questions_per_attempt}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Attempts used</dt>
                      <dd className="font-medium text-slate-900">
                        {quiz.my_attempts_used ?? 0} / {quiz.max_attempts}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Best score</dt>
                      <dd className="font-medium text-slate-900">
                        {formatScore(quiz.my_best_score, quiz.max_score)}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3">
                  <span className="text-xs text-slate-500">
                    By {quiz.owner?.username || 'Teacher'}
                  </span>
                  <Link
                    to={`/quizzes/${quiz.id}`}
                    className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
                  >
                    View quiz
                  </Link>
                </div>
              </article>
            ))}
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-slate-200 pt-4 text-sm text-slate-600">
            <span>
              Page {page} · {data.count} {data.count === 1 ? 'quiz' : 'quizzes'}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={!data.previous || page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={!data.next}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  )
}
