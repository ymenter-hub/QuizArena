# QuizArena: context for AI assistants

Paste this file, then `docs/API_CONTRACT.md`, at the start of every AI session. Whatever the AI proposes must follow both files. If you disagree with a rule, change the file in a PR first, then the code.

## 1. What we are building

QuizArena: teachers create timed multiple-choice quizzes, students take them, the **server** controls the clock and does the marking, and a leaderboard ranks students. University project (4 weeks, 3 students, free hosting only). Graded on: code quality and layering, database design and performance, tests, security, working MVP and business rules, deployment, UML fidelity to the code, and an individual live code audit. Every member must be able to explain every line they commit.

## 2. Stack (fixed, do not suggest alternatives)

- Backend: Python, Django REST Framework, Serializers, Django ORM, Django migrations, SimpleJWT, drf-spectacular, django-cors-headers, WhiteNoise, gunicorn. Tests: pytest + pytest-django. Format: black. Lint: ruff.
- Database: PostgreSQL on Neon (`DATABASE_URL`).
- Frontend: React + Vite, React Router, Context API (no Redux, no Zustand), Tailwind CSS. Lint/format: ESLint + Prettier.
- Hosting: Vercel (frontend), Render free web service (API), Neon (DB). CI: GitHub Actions (lint, pytest, `npm run build`).
- No paid service, no credit card. No uploaded file may be stored on Render's disk.

### Versions and conventions already in the code (do not use older syntax)

- Python 3.13. Django 5.2 LTS (not 6.x: SimpleJWT 5.5 does not support it), DRF 3.18. The files `backend/requirements.txt` (runtime) and `requirements-dev.txt` (pytest, black, ruff) are the source of truth for versions.
- Backend commands run from `backend/` with the virtualenv active, using `python` (not `py`): `python manage.py ...`, `pytest`, `black`, `ruff`. The environment is read only in `config/settings.py`, with django-environ. Line length is 100 for black and ruff; ruff rules E, F, I, B.
- The user model is `accounts.User` (`AbstractUser` plus `role`), `AUTH_USER_MODEL = "accounts.User"`. The only password hasher is Argon2. Migration `accounts/0001_initial` exists; never edit a merged migration, add a new one.
- Frontend (JavaScript, not TypeScript): React 19, Vite 8, React Router 8 (import from `react-router`, never `react-router-dom`), Tailwind CSS 4 (plugin `@tailwindcss/vite` and `@import 'tailwindcss'` in `src/index.css`; there is no `tailwind.config.js`), ESLint 10 flat config (`eslint.config.js`). Prettier style: no semicolons, single quotes, width 100.
- The environment is read only in `frontend/src/api/config.js` (`API_URL`, `HEALTH_URL`). `GET /health/` is outside `/api`, so `HEALTH_URL` is built from the origin.
- CI (`.github/workflows/ci.yml`) has two jobs, Backend and Frontend. Both must be green before a pull request is merged.

## 3. Repository layout

```
backend/   config/ (settings, urls)  apps/{accounts,quizzes,attempts,imports}/  requirements.txt  requirements-dev.txt  pytest.ini  build.sh  .env.example
frontend/  src/{api,context,pages,components,hooks,utils}  public/templates/  vercel.json  .env.example
docs/      API_CONTRACT.md AI_CONTEXT.md ADR.md DEPLOYMENT.md SPRINT_1.md SPRINT_2.md  uml/ (PlantUML: src/*.puml, img/*.svg)  kanban/
docs/sample_data/  questions_template.csv  questions_dirty.csv  questions_dirty.json
.github/workflows/ci.yml
```

Each Django app: `models.py`, `serializers.py`, `views.py`, `services.py` (or `services/` package), `permissions.py`, `urls.py`, `tests/`.

## 4. Architecture rules

- Layers: **views/viewsets (thin) → services (business logic) → models/ORM**. Serializers validate and shape input/output. No business rule inside a view, a serializer or a React component.
- Put rules in **pure functions** that take plain values and touch no database, so they are unit-testable. Required ones: `compute_score`, `is_within_deadline`, `draw_questions`, `can_transition` (attempt status), `normalize_row` and `validate_row` (import).
- Use the ORM only, never raw SQL or string-built queries. Avoid N+1: `select_related` / `prefetch_related`, aggregates for the leaderboard and stats. Index every foreign key and every column used in `filter` or `order_by` (see section 3 of the contract).
- Wrap multi-step writes in `transaction.atomic()`. Use `select_for_update()` on the attempt when submitting. Rely on the DB constraints listed in the contract (one IN_PROGRESS attempt per student and quiz, one correct choice per question).
- Time: always `django.utils.timezone.now()`, `USE_TZ = True`. Money-like values (`points`, `score`): `Decimal`, never float.
- One custom error handler (`backend/config/exceptions.py`) produces the error body from the contract. Never return a stack trace. `DEBUG=False` in production.

## 5. Security rules (graded)

- Passwords: Argon2 (`argon2-cffi`) or bcrypt hasher configured in `PASSWORD_HASHERS`. Django's default PBKDF2 is not accepted.
- Auth: JWT with expiry. Every route is protected by a DRF permission class (`IsTeacher`, `IsStudent`, plus ownership checks). Object of another user: **404**. Wrong role: **403**.
- Student-facing serializers must **never** include `is_correct`. Use separate serializer classes for teachers and students, and add a test that proves it.
- Teacher registration requires `TEACHER_INVITE_CODE`.
- Validate every input with serializers on the backend and in the React forms. Files: type, size and row limits, parsed in memory.
- CORS and CSRF origins: only the Vercel URL and localhost. No secret in code or in git history: use environment variables, keep `.env` ignored and `.env.example` complete. Never paste secrets, tokens or database URLs into an AI prompt.

## 6. Locked product decisions

1. Roles `TEACHER` and `STUDENT`. Login by username and password.
2. A quiz has a pool of questions (each with difficulty EASY/MEDIUM/HARD, 2 to 4 choices, exactly one correct) and a draw rule (how many per difficulty). Questions belong to one quiz. No shared bank.
3. Quiz status: DRAFT → PUBLISHED → CLOSED. Content, scoring and draw can change only in DRAFT. Unpublish and delete only if no attempt exists. Closing a quiz does not cancel attempts already in progress; only new attempts are refused.
4. Starting an attempt draws the random subset on the server, stores `started_at` and `deadline_at`, and returns the questions without answers. If an attempt is already IN_PROGRESS the same one is returned (resume), never a new draw.
5. Late submission (after `deadline_at` + margin) is rejected: attempt EXPIRED, score 0, HTTP 409. Abandoned attempts expire lazily, with no cron.
6. `max_attempts` per student, default 1; every attempt counts, including EXPIRED ones. Errors are checked in this order: 401, 403, 404, 409, 400. Leaderboard uses the best submitted attempt, ordered by score then faster time.
7. Score: `points_correct` right, `points_wrong` wrong (negative), 0 blank, floored at 0.
8. Corrections are shown right after submitting.
9. Import: CSV or JSON with the exact formats and reason codes of the contract, plus Open Trivia DB (multiple choice only). The import always returns a report of accepted and rejected rows.
10. Out of scope: email verification, password reset, admin role, groups, question reordering, true/false and multi-answer questions, late penalty mode, i18n.

## 7. Frontend rules

- Routes: `/login`, `/register`; teacher: `/teacher` (my quizzes), `/teacher/quizzes/new`, `/teacher/quizzes/:id` (settings, questions, import), `/teacher/quizzes/:id/results`; student: `/quizzes` (catalog), `/quizzes/:id` (details, start or resume, leaderboard), `/attempts/:id` (taking, then result), `/my-attempts`.
- One `AuthContext` (Context API with `useReducer`): user, tokens, login, logout. One API client module that adds the token, refreshes it on 401 and retries once, sets a timeout, and turns errors into `{code, detail, errors}`.
- Every API call shows a loading state and an error state. Never a white screen: use an error boundary. On app start call `GET /health/`; if it takes more than a few seconds show a "server waking up" banner (Render free tier sleeps).
- The countdown starts from `remaining_seconds` returned by the server and counts down locally. The server decides, the browser only displays. Auto-submit at zero, disable the submit button while sending, warn before leaving the page, and handle a 409 `attempt_expired` with a clear message.
- Role-based route guards. Components are reusable and small; API calls live in `src/api`, not in components.

## 8. Testing rules

- At least 5 unit tests of pure business logic (aim for 8), at least 2 integration tests with DRF `APIClient` (aim for 4). Tests are independent, deterministic and use a test database, never Neon production.
- A test is only good if it fails when the rule is broken. After the AI writes a test, break the rule on purpose and check the test goes red.
- Use `docs/sample_data/` as import fixtures. Expected counts are in the contract.
- Read error answers with `response.json()["code"]`, the JSON the frontend receives. Never assert on `response.data[...]`: it is a Python object that can look right while the JSON is wrong.

## 9. Git and quality

- Branches `feat/<name>` and `fix/<name>`, never commit to `main`. One PR per ticket, reviewed and approved by another member. Commit messages in the form `feat: ...`, `fix: ...`, `test: ...`, `docs: ...`, `chore: ...`, written by the author.
- Before every commit: `black`, `ruff`, `pytest`, `eslint`, `prettier`, `npm run build` must pass (CI runs the same).
- Do not add a dependency without a reason. Remove unused ones.

## 10. How to work with your AI

1. Paste this file and the contract first. Give the AI one small ticket at a time, with the file paths involved. Tell it you work on Windows with Git Bash, so commands fit your shell.
2. Ask it to explain its code and its trade-offs, then read the whole diff yourself. If you cannot explain a line, rewrite or simplify it.
3. Run the code and the tests yourself. Do not trust "this should work".
4. The AI must not invent endpoints, fields or status codes: the contract is the source. If the contract is wrong, fix the contract in a PR.
5. Practice the live audit without the AI: navigate your code, change a rule (for example the scoring scale or the network margin), and trace a bug across React, API and database.
