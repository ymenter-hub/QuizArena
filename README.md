# QuizArena

![CI](https://github.com/ymenter-hub/QuizArena/actions/workflows/ci.yml/badge.svg?branch=main)

QuizArena is a timed-quiz and leaderboard platform. Teachers create quizzes (by hand, by file import
or from the Open Trivia DB) and share them; students take them against the clock and compete on a
leaderboard. Project 8 of the "Projets GL 2025/2026" course.

- **Live app:** _to be added after deployment_
- **API docs (Swagger):** _to be added after deployment_
- **Demo video:** _to be added_

## Team

| Member | GitHub | Main focus |
| ------ | ------ | ---------- |
| Yahia  | [@ymenter-hub](https://github.com/ymenter-hub) | Documentation and CI/CD  |
| _Name_ | [@miroubnd](https://github.com/miroubnd) | Backend |
| _Name_ | [@islammen](https://github.com/islammen) | Frontend |

## Stack

| Layer      | Tools                                                             |
| ---------- | ----------------------------------------------------------------- |
| Backend    | Django 5.2 LTS, Django REST Framework, SimpleJWT, drf-spectacular |
| Database   | PostgreSQL on Neon (Django ORM and migrations)                    |
| Frontend   | React, Vite, React Router, Context API, Tailwind CSS              |
| Quality    | black, ruff, pytest, ESLint, Prettier, GitHub Actions             |
| Deployment | Render (API), Vercel (frontend), Neon (database)                  |

## Run it locally

You need Git, Python 3.13 and Node.js 22. Clone the repository first:

```bash
git clone https://github.com/ymenter-hub/QuizArena.git
cd QuizArena
```

### Backend (http://localhost:8000)

```bash
cd backend
python -m venv .venv               # Windows: py -3.13 -m venv .venv
source .venv/bin/activate          # Git Bash on Windows: source .venv/Scripts/activate
pip install -r requirements-dev.txt
cp .env.example .env               # then edit .env: set SECRET_KEY and DATABASE_URL
python manage.py migrate
python manage.py runserver
```

Generate a `SECRET_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
`DATABASE_URL` is your own Neon `dev` branch (direct connection) or a local PostgreSQL.
Never commit `.env` and never paste it anywhere public.

Check it works: open http://localhost:8000/health/ (`{"status": "ok"}`) and http://localhost:8000/docs/.

### Frontend (http://localhost:5173)

In a second terminal:

```bash
cd frontend
npm ci
cp .env.example .env               # VITE_API_URL=http://localhost:8000/api
npm run dev
```

### Quality checks (the same ones CI runs)

```bash
# backend/
black --check . && ruff check . && pytest
# frontend/
npm run lint && npm run format:check && npm run build
```

## Documentation

- [API contract](docs/API_CONTRACT.md): every endpoint, status code and error format
- [AI context](docs/AI_CONTEXT.md): rules and conventions to paste into any AI assistant
- [UML diagrams](docs/uml/README.md)
- [Sample import files](docs/sample_data/)

## Contributing

Branch from `main` (`feat/<ticket>-<topic>`), one pull request per ticket, another member approves
before merging. Commit messages start with `feat:`, `fix:`, `docs:` or `chore:`. Never commit to
`main` directly and never commit secrets.