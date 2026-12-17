import { Route, Routes } from 'react-router'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'

// Later tickets add the real routes listed in docs/AI_CONTEXT.md (section 7).
export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
