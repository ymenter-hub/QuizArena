import { Link } from 'react-router'

export default function NotFound() {
  return (
    <main className="mx-auto max-w-3xl p-8">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <Link to="/" className="mt-4 inline-block text-indigo-600 underline">
        Back to the home page
      </Link>
    </main>
  )
}
