import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { listMyAttempts, startOrResumeAttempt } from '../api/attempts.js'
import { getQuiz } from '../api/quizzes.js'
import StatusBadge from '../components/StatusBadge.jsx'
import {
  DIFFICULTY_ORDER,
  formatDateTime,
  formatDuration,
  formatScore,
  getStartAttemptState,
} from '../utils/quizFormatters.js'

export default function StudentQuizDetail() {
  const { id } = useParams()
  const navigate = useNavigate()

  const [reloadCount, setReloadCount] = useState(0)
  const requestKey = `${id}:${reloadCount}`

  const [state, setState] = useState({
    key: '',
    quiz: null,
    attempts: [],
    error: null,
  })
  const [isStarting, setIsStarting] = useState(false)
  const [startErrorState, setStartErrorState] = useState({ quizId: '', message: '' })

  useEffect(() => {
    let cancelled = false

    Promise.all([getQuiz(id), listMyAttempts({ quiz: id })])
      .then(([quiz, attemptsPage]) => {
        if (!cancelled) {
          setState({
            key: requestKey,
            quiz,
            attempts: attemptsPage?.results || [],
            error: null,
          })
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setState({ key: requestKey, quiz: null, attempts: [], error })
        }
      })

    return () => {
      cancelled = true
    }
  }, [id, requestKey])

  const isLoading = state.key !== requestKey
  const { quiz, attempts, error } = state
  const startError = startErrorState.quizId === id ? startErrorState.message : ''

  const handleStartOrResume = async () => {
    setStartErrorState({ quizId: id, message: '' })
    setIsStarting(true)

    try {
      const attempt = await startOrResumeAttempt(id)
      navigate(`/attempts/${attempt.id}`, { state: { attempt } })
    } catch (err) {
      setStartErrorState({
        quizId: id,
        message: err?.detail || 'Could not start or resume this quiz.',
      })
      if (err?.status === 409) {
        setReloadCount((c) => c + 1)
      }
    } finally {
      setIsStarting(false)
    }
  }

  if (isLoading) {
    return (
      <section className="mx-auto max-w-4xl py-8">
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          Loading quiz details...
        </div>
      </section>
    )
  }

  if (error) {
    const isNotFound = error.code === 'not_found' || error.status === 404
    return (
      <section className="mx-auto max-w-4xl py-8">
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-center">
          <h1 className="text-lg font-semibold text-red-900">
            {isNotFound ? 'Quiz not found' : 'Could not load quiz'}
          </h1>
          <p className="mt-2 text-sm text-red-700">
            {error.detail || 'This quiz does not exist or is not available to you.'}
          </p>
          <div className="mt-4 flex justify-center gap-3">
            <Link
              to="/quizzes"
              className="rounded-md border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100"
            >
              Back to catalog
            </Link>
            {!isNotFound && (
              <button
                type="button"
                onClick={() => setReloadCount((c) => c + 1)}
                className="rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-800"
              >
                Retry
              </button>
            )}
          </div>
        </div>
      </section>
    )
  }

  const startState = getStartAttemptState(quiz, attempts)

  return (
    <section className="mx-auto max-w-4xl space-y-6 py-8">
      <div>
        <Link to="/quizzes" className="text-sm font-medium text-indigo-600 hover:underline">
          &larr; Back to Quiz Catalog
        </Link>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">{quiz.title}</h1>
            <p className="mt-1 text-xs text-slate-500">
              Created by {quiz.owner?.username || 'Teacher'} · {formatDateTime(quiz.created_at)}
            </p>
          </div>
          <StatusBadge status={quiz.status} />
        </div>

        {quiz.description && <p className="mt-4 text-sm text-slate-700">{quiz.description}</p>}

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <h2 className="text-sm font-semibold text-slate-900">Quiz Rules</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600">Time limit</dt>
                <dd className="font-medium text-slate-900">
                  {formatDuration(quiz.duration_seconds)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600">Questions per attempt</dt>
                <dd className="font-medium text-slate-900">{quiz.questions_per_attempt}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600">Scoring</dt>
                <dd className="font-medium text-slate-900">
                  +{quiz.points_correct} right / {quiz.points_wrong} wrong / 0 blank
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600">Maximum score</dt>
                <dd className="font-medium text-slate-900">{quiz.max_score} (min 0)</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600">Max attempts</dt>
                <dd className="font-medium text-slate-900">{quiz.max_attempts}</dd>
              </div>
            </dl>

            {quiz.draw && (
              <div className="mt-3 border-t border-slate-200 pt-3">
                <p className="text-xs font-medium text-slate-500">Question mix</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {DIFFICULTY_ORDER.map((level) => (
                    <span
                      key={level}
                      className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                    >
                      {level}: {quiz.draw[level] ?? 0}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="flex flex-col justify-between rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Your Progress</h2>
              <dl className="mt-3 space-y-2 text-sm">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-600">Attempts used</dt>
                  <dd className="font-medium text-slate-900">
                    {quiz.my_attempts_used ?? 0} / {quiz.max_attempts}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-600">Best score</dt>
                  <dd className="font-medium text-slate-900">
                    {formatScore(quiz.my_best_score, quiz.max_score)}
                  </dd>
                </div>
              </dl>
              <p className="mt-3 text-xs text-slate-500">
                The timer runs on the server and cannot be paused once started. Every attempt counts
                toward the limit, including expired ones.
              </p>
            </div>

            <div className="mt-5">
              {startError && (
                <div
                  role="alert"
                  className="mb-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {startError}
                </div>
              )}

              <button
                type="button"
                onClick={handleStartOrResume}
                disabled={startState.disabled || isStarting}
                className="w-full rounded-md bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
              >
                {isStarting
                  ? startState.action === 'resume'
                    ? 'Resuming...'
                    : 'Starting...'
                  : startState.label}
              </button>

              {startState.reason && (
                <p className="mt-2 text-xs text-slate-600">{startState.reason}</p>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-slate-900">Your Attempts on This Quiz</h2>
          <Link to="/my-attempts" className="text-xs font-medium text-indigo-600 hover:underline">
            View all attempts
          </Link>
        </div>

        {attempts.length === 0 ? (
          <p className="mt-3 text-sm text-slate-600">You have not attempted this quiz yet.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Started</th>
                  <th className="py-2 pr-4">Score</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {attempts.map((attempt) => (
                  <tr key={attempt.id}>
                    <td className="py-3 pr-4">
                      <StatusBadge status={attempt.status} />
                    </td>
                    <td className="py-3 pr-4 text-slate-700">
                      {formatDateTime(attempt.started_at)}
                    </td>
                    <td className="py-3 pr-4 font-medium text-slate-900">
                      {attempt.status === 'IN_PROGRESS'
                        ? '—'
                        : formatScore(attempt.score, attempt.max_score ?? quiz.max_score)}
                    </td>
                    <td className="py-3 text-right">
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
        )}
      </div>
    </section>
  )
}
