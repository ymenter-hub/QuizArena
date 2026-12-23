import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { listMyAttempts } from '../api/attempts.js'
import StatusBadge from '../components/StatusBadge.jsx'
import { formatDateTime, formatScore } from '../utils/quizFormatters.js'

export default function MyAttempts() {
  const [page, setPage] = useState(1)
  const [reloadCount, setReloadCount] = useState(0)
  const requestKey = `${page}:${reloadCount}`

  const [state, setState] = useState({
    key: '',
    data: null,
    error: null,
  })

  useEffect(() => {
    let cancelled = false

    listMyAttempts({ page })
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
  }, [page, requestKey])

  const isLoading = state.key !== requestKey
  const { data, error } = state
  const attempts = data?.results || []

  return (
    <section className="mx-auto max-w-5xl py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Attempts</h1>
          <p className="mt-1 text-sm text-slate-600">
            Track your in-progress, submitted, and expired quiz attempts.
          </p>
        </div>

        <Link
          to="/quizzes"
          className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Browse quizzes
        </Link>
      </div>

      {isLoading ? (
        <div className="mt-8 rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          Loading your attempts...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="mt-8 rounded-xl border border-red-200 bg-red-50 p-6 text-center"
        >
          <p className="text-sm font-medium text-red-800">
            {error.detail || 'Could not load your attempts.'}
          </p>
          <button
            type="button"
            onClick={() => setReloadCount((c) => c + 1)}
            className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-800"
          >
            Retry
          </button>
        </div>
      ) : attempts.length === 0 ? (
        <div className="mt-8 rounded-xl border border-slate-200 bg-white p-8 text-center">
          <p className="text-sm font-medium text-slate-700">No attempts yet.</p>
          <p className="mt-1 text-xs text-slate-500">
            Pick an open quiz from the catalog to start your first attempt.
          </p>
          <Link
            to="/quizzes"
            className="mt-4 inline-block rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Go to Quiz Catalog
          </Link>
        </div>
      ) : (
        <>
          <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                  <th className="px-4 py-3">Quiz</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Score</th>
                  <th className="px-4 py-3">Started</th>
                  <th className="px-4 py-3">Submitted / Deadline</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {attempts.map((attempt) => (
                  <tr key={attempt.id}>
                    <td className="px-4 py-3 font-medium">
                      <Link
                        to={`/quizzes/${attempt.quiz_id}`}
                        className="text-indigo-600 hover:underline"
                      >
                        Quiz #{attempt.quiz_id}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={attempt.status} />
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {attempt.status === 'IN_PROGRESS'
                        ? '—'
                        : formatScore(attempt.score, attempt.max_score)}
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {formatDateTime(attempt.started_at)}
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {attempt.submitted_at
                        ? formatDateTime(attempt.submitted_at)
                        : formatDateTime(attempt.deadline_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/attempts/${attempt.id}`}
                        className="font-medium text-indigo-600 hover:underline"
                      >
                        {attempt.status === 'IN_PROGRESS'
                          ? 'Resume'
                          : attempt.status === 'SUBMITTED'
                            ? 'View result'
                            : 'View details'}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-slate-200 pt-4 text-sm text-slate-600">
            <span>
              Page {page} · {data.count} {data.count === 1 ? 'attempt' : 'attempts'}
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
