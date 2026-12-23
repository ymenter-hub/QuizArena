import { Route, Routes } from 'react-router'
import GuestRoute from './components/GuestRoute.jsx'
import Navbar from './components/Navbar.jsx'
import ProtectedRoute from './components/ProtectedRoute.jsx'
import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import MyAttempts from './pages/MyAttempts.jsx'
import NotFound from './pages/NotFound.jsx'
import Register from './pages/Register.jsx'
import StudentQuizDetail from './pages/StudentQuizDetail.jsx'
import StudentQuizzes from './pages/StudentQuizzes.jsx'

function RoutePlaceholder({ title }) {
  return (
    <section className="mx-auto max-w-2xl py-12 text-center">
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      <p className="mt-2 text-sm text-slate-600">This page will be implemented in the next task.</p>
    </section>
  )
}

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar />
      <main className="mx-auto max-w-6xl px-4">
        <Routes>
          <Route path="/" element={<Home />} />

          <Route element={<GuestRoute />}>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['TEACHER']} />}>
            <Route path="/teacher" element={<RoutePlaceholder title="Teacher: My Quizzes" />} />
            <Route
              path="/teacher/quizzes/new"
              element={<RoutePlaceholder title="Teacher: Create Quiz" />}
            />
            <Route
              path="/teacher/quizzes/:id"
              element={<RoutePlaceholder title="Teacher: Edit Quiz" />}
            />
            <Route
              path="/teacher/quizzes/:id/results"
              element={<RoutePlaceholder title="Teacher: Quiz Results" />}
            />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['STUDENT']} />}>
            <Route path="/quizzes" element={<StudentQuizzes />} />
            <Route path="/quizzes/:id" element={<StudentQuizDetail />} />
            <Route path="/attempts/:id" element={<RoutePlaceholder title="Student: Attempt" />} />
            <Route path="/my-attempts" element={<MyAttempts />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  )
}
