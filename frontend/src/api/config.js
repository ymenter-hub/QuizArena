// The only file that reads the environment. VITE_API_URL looks like https://host/api
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api'

// GET /health/ sits outside /api (docs/API_CONTRACT.md, section 1), so rebuild it from the origin.
export const HEALTH_URL = new URL('/health/', API_URL).toString()
