# QuizArena API contract

Single source of truth for frontend and backend. If code and this file disagree, fix one of them in the same PR.
Stack: Django REST Framework, PostgreSQL (Neon), SimpleJWT, drf-spectacular (Swagger UI at `/docs/`).

## 1. Conventions

- Base path `/api/`, trailing slashes everywhere. `GET /health/` (no auth, no DB) and `GET /docs/` sit outside `/api/`. OpenAPI schema at `/api/schema/`.
- Auth header: `Authorization: Bearer <access_token>`. Access token lifetime 60 min, refresh token 7 days (both from env). The frontend API client must refresh the access token on a 401 and retry once, because a quiz can last longer than a token.
- JSON only (except the file upload, which is `multipart/form-data`). Timestamps are ISO 8601 UTC (`2026-12-20T10:15:30Z`, `USE_TZ = True`). Decimal values (scores, points) are serialized as strings (`"13.50"`).
- Lists are paginated: `{"count": 42, "next": "...", "previous": null, "results": [...]}`, page size 20, `?page=2`.
- Roles: `TEACHER`, `STUDENT`. Wrong role: **403**. Resource that belongs to someone else, or that the caller may not know exists (a student asking for a draft quiz, an attempt of another student): **404**.
- Validation errors are **400** (DRF default; **422 is not used**).
- Every route except register, login, refresh, `/health/`, `/docs/` and `/api/schema/` answers **401** `not_authenticated` without a valid token, even when its table below does not repeat it; an expired or malformed access token gives the same answer, and `token_invalid` is only used by the refresh endpoint.
- Order of checks, so that the same mistake always gives the same status: **401** (who are you) → **403** (wrong role) → **404** (not yours, or hidden) → **409** (wrong state) → **400** (invalid body). Example: a late submission with a malformed body gives 409 `attempt_expired`, not 400.

### Error body (every non-2xx)

```json
{ "code": "quiz_locked", "detail": "Questions can only be edited while the quiz is a draft." }
```

```json
{ "code": "validation_error", "detail": "Invalid input.", "errors": { "title": ["This field is required."] } }
```

`errors` is present for `validation_error` (the messages per field) and for `publish_blocked` (`errors.problems`), and for no other code. Implemented by one DRF exception handler, `backend/config/exceptions.py`. Unknown URLs and server crashes answer the same JSON (`not_found`, `server_error`).

| Code | HTTP | Meaning |
| --- | --- | --- |
| `validation_error` | 400 | Invalid body or query (field errors in `errors`) |
| `publish_blocked` | 400 | Quiz cannot be published (problems in `errors.problems`) |
| `unsupported_file_type`, `file_too_large`, `empty_file`, `invalid_encoding`, `invalid_json`, `missing_columns`, `too_many_rows`, `no_results` | 400 | Whole-file import problems (see section 6) |
| `not_authenticated`, `invalid_credentials`, `token_invalid` | 401 | Missing, wrong or expired credentials |
| `permission_denied`, `invalid_invite_code` | 403 | Wrong role or wrong teacher invite code |
| `not_found` | 404 | Does not exist or is not yours |
| `quiz_locked` | 409 | Quiz is not a draft, content cannot change |
| `quiz_has_attempts` | 409 | Delete or unpublish refused because attempts exist |
| `invalid_status_transition` | 409 | e.g. close a draft |
| `parse_error` | 400 | The body is not valid JSON |
| `method_not_allowed` | 405 | Wrong HTTP method for this URL |
| `server_error` | 500 | Unexpected crash. No details are sent, the cause is in the server log |
| `quiz_not_open` | 409 | Starting an attempt on a quiz that is not PUBLISHED |
| `max_attempts_reached` | 409 | The student used all attempts |
| `attempt_closed` | 409 | Submit on an attempt that is already SUBMITTED or EXPIRED |
| `attempt_expired` | 409 | Submitted after `deadline_at` + margin; the attempt is now EXPIRED |
| `external_api_unavailable` | 503 | Open Trivia DB timeout, error or rate limit; nothing was imported |

`publish_blocked` carries a list of problems in `errors.problems`; each problem has a `code`: `not_enough_questions` (with `difficulty`, `needed`, `available`) or `no_draw_configured`.

## 2. Permissions

| Area | Anonymous | Student | Teacher (owner) | Teacher (not owner) |
| --- | --- | --- | --- | --- |
| Register, login, refresh, health | yes | yes | yes | yes |
| List/get quizzes | no | PUBLISHED + CLOSED only | own quizzes, any status | own quizzes only |
| Create/edit/delete quiz, questions, import | no | 403 | yes (edit only in DRAFT) | 404 |
| Publish / unpublish / close | no | 403 | yes | 404 |
| Start attempt, submit, my attempts | no | yes (own) | 403 | 403 |
| Leaderboard (only while the quiz is PUBLISHED or CLOSED, otherwise 404 for everyone) | no | yes | yes | yes |
| Results (all attempts, per-question stats) | no | 403 | yes | 404 |

## 3. Domain model (Django models)

| Model | Fields | Rules and indexes |
| --- | --- | --- |
| `User` (AbstractUser) | `username`, `email`, `password`, `role` | Custom model, `AUTH_USER_MODEL` set before the first migration. Hasher: Argon2 or bcrypt |
| `Quiz` | `owner` FK, `title`, `description`, `status` (DRAFT/PUBLISHED/CLOSED), `duration_seconds`, `points_correct`, `points_wrong`, `max_attempts`, `created_at` | Index `(owner, status)`, `(status)` |
| `QuizDrawRule` | `quiz` FK, `difficulty`, `count` | Unique `(quiz, difficulty)` |
| `Question` | `quiz` FK, `text`, `difficulty`, `source` (MANUAL/IMPORT/OPENTDB) | Index `(quiz, difficulty)` |
| `Choice` | `question` FK, `text`, `is_correct`, `position` | 2 to 4 per question. Partial unique constraint: one `is_correct=True` per question |
| `Attempt` | `quiz` FK, `student` FK, `status`, `started_at`, `deadline_at`, `submitted_at`, `score` | Partial unique `(quiz, student)` where `status='IN_PROGRESS'`. Index `(quiz, student, status)`, `(status, deadline_at)` |
| `AttemptQuestion` | `attempt` FK, `question` FK, `position` | The drawn questions. Unique `(attempt, question)` |
| `AttemptAnswer` | `attempt` FK, `question` FK, `choice` FK null, `is_correct`, `points` | Created at submit. Unique `(attempt, question)` |
| `ImportReport` | `quiz` FK, `created_by` FK, `source` (FILE_CSV/FILE_JSON/OPENTDB), `filename`, `total_rows`, `imported`, `rejected`, `created_at` | Index `(quiz, created_at)` |
| `ImportRowError` | `report` FK, `row`, `code`, `message`, `raw` JSON | |

Value limits: `duration_seconds` 30 to 10800; `points_correct` > 0 and ≤ 10; `points_wrong` between -10 and 0; `max_attempts` 1 to 10 (default 1); each draw count 0 to 50, sum ≥ 1; question text ≤ 500 chars; choice text ≤ 200 chars; 2 to 4 choices per question, exactly one correct, texts distinct ignoring case.

## 4. State machines

```
Quiz     DRAFT --publish--> PUBLISHED --close--> CLOSED (final)
         PUBLISHED --unpublish (only if no attempt exists)--> DRAFT

Attempt  IN_PROGRESS --submit, now <= deadline_at + margin--> SUBMITTED (final)
         IN_PROGRESS --now > deadline_at + margin, seen on any start/read/submit/results--> EXPIRED (final)
```

Closing a quiz does not touch attempts already in progress: they can still be submitted until their own `deadline_at` + margin. Only new attempts are refused (`quiz_not_open`).

Timer rules (the core of the project):

1. `deadline_at = started_at + quiz.duration_seconds`, copied at start so later quiz edits cannot change it.
2. The server accepts a submission while `now <= deadline_at + margin`. Margin = `ATTEMPT_NETWORK_MARGIN_SECONDS` (default 5). Later: the attempt becomes EXPIRED with score `0.00` and the call returns **409 `attempt_expired`**. Commit the EXPIRED status first, then return the response; do not raise inside `transaction.atomic()` or the status change rolls back.
3. No cron job (Render free tier): expiry is lazy. Call `expire_if_overdue(attempt, now)` on start, GET, submit; call a bulk `UPDATE ... WHERE status='IN_PROGRESS' AND deadline_at < now - margin` before computing my-attempts and teacher results.
4. Correct answers (`is_correct`) never appear in any response while the attempt is IN_PROGRESS.
5. Score = sum of `points_correct` (right), `points_wrong` (wrong), 0 (blank), floored at 0. Use `Decimal`, never float.
6. Submit uses `select_for_update()` on the attempt inside `transaction.atomic()` so a double click cannot score twice.

## 5. Endpoints

### Auth

| Method | Path | Who | Body / result | Errors |
| --- | --- | --- | --- | --- |
| POST | `/api/auth/register/` | anonymous | `{username, email, password, role, invite_code?}` → **201** `{id, username, email, role}` | 400, 403 `invalid_invite_code` |
| POST | `/api/auth/login/` | anonymous | `{username, password}` → **200** `{access, refresh, user: {id, username, email, role}}` | 401 `invalid_credentials` |
| POST | `/api/auth/refresh/` | anonymous | `{refresh}` → **200** `{access}` | 401 `token_invalid` |
| GET | `/api/auth/me/` | any | **200** user | 401 |

`role: "TEACHER"` requires `invite_code` equal to the env var `TEACHER_INVITE_CODE`; wrong or missing code gives 403. Students need no code. Password: at least 8 characters, Django validators.

### Quizzes

| Method | Path | Who | Result | Errors |
| --- | --- | --- | --- | --- |
| GET | `/api/quizzes/?status=` | any | **200** page of quizzes (teacher: own, any status; student: PUBLISHED and CLOSED) | 401 |
| POST | `/api/quizzes/` | teacher | **201** quiz in DRAFT | 400, 403 |
| GET | `/api/quizzes/{id}/` | owner / student | **200** quiz | 404 |
| PATCH | `/api/quizzes/{id}/` | owner | **200** quiz. Outside DRAFT only `title` and `description` can change | 400, 404, 409 `quiz_locked` |
| DELETE | `/api/quizzes/{id}/` | owner | **204** | 404, 409 `quiz_has_attempts` |
| POST | `/api/quizzes/{id}/publish/` | owner | **200** quiz (PUBLISHED) | 400 `publish_blocked`, 409 `invalid_status_transition` |
| POST | `/api/quizzes/{id}/unpublish/` | owner | **200** quiz (DRAFT) | 409 `quiz_has_attempts`, `invalid_status_transition` |
| POST | `/api/quizzes/{id}/close/` | owner | **200** quiz (CLOSED) | 409 `invalid_status_transition` |

Quiz object:

```json
{
  "id": 12, "title": "Web basics", "description": "HTTP, SQL, JS", "status": "PUBLISHED",
  "duration_seconds": 600, "points_correct": "2.00", "points_wrong": "-0.50", "max_attempts": 1,
  "draw": { "EASY": 4, "MEDIUM": 3, "HARD": 3 },
  "questions_per_attempt": 10, "max_score": "20.00",
  "owner": { "id": 3, "username": "teacher_demo" }, "created_at": "2026-12-20T09:00:00Z",
  "pool": { "EASY": 10, "MEDIUM": 8, "HARD": 5 },
  "my_attempts_used": 0, "my_best_score": null
}
```

`pool` is teacher-only. `my_attempts_used` and `my_best_score` are student-only. `PATCH` accepts `draw` as a whole map. Publishing is blocked with:

```json
{ "code": "publish_blocked", "detail": "The quiz cannot be published.",
  "errors": { "problems": [ { "code": "not_enough_questions", "difficulty": "HARD", "needed": 3, "available": 1 },
                            { "code": "no_draw_configured" } ] } }
```

### Questions (owner, DRAFT only; any other status gives 409 `quiz_locked`)

| Method | Path | Result | Errors |
| --- | --- | --- | --- |
| GET | `/api/quizzes/{id}/questions/?difficulty=` | **200** page of questions with `is_correct` | 404 |
| POST | `/api/quizzes/{id}/questions/` | **201** question | 400, 404, 409 |
| GET / PATCH / DELETE | `/api/quizzes/{id}/questions/{qid}/` | **200** / **200** / **204**. `PATCH` with `choices` replaces all choices | 400, 404, 409 |

```json
{ "id": 55, "text": "What does HTTP stand for?", "difficulty": "EASY", "source": "MANUAL",
  "choices": [ { "id": 1, "text": "HyperText Transfer Protocol", "is_correct": true },
               { "id": 2, "text": "High Transfer Text Process", "is_correct": false } ] }
```

Create body: `{text, difficulty, choices: [{text, is_correct}]}`.

### Import (owner, DRAFT only)

| Method | Path | Result | Errors |
| --- | --- | --- | --- |
| POST | `/api/quizzes/{id}/import/file/` | **201** report. Multipart field `file`, `.csv` or `.json`. Returned with 201 even when some rows are rejected | 400 (file problems), 404, 409 |
| POST | `/api/quizzes/{id}/import/opentdb/` | **201** report. Body `{amount: 1-50, difficulty?: "EASY"|"MEDIUM"|"HARD", category?: int}` | 400 `no_results`, 404, 409, 503 `external_api_unavailable` |
| GET | `/api/opentdb/categories/` | **200** `[{id, name}]`, cached 24 h | 503 |
| GET | `/api/quizzes/{id}/imports/` | **200** page of reports (counts only, no rejected rows) | 404 |
| GET | `/api/quizzes/{id}/imports/{rid}/` | **200** full report | 404 |

Report:

```json
{ "id": 7, "quiz_id": 12, "source": "FILE_CSV", "filename": "questions_dirty.csv",
  "total_rows": 16, "imported": 6, "rejected": 10, "created_at": "2026-12-20T09:30:00Z",
  "rejected_rows": [ { "row": 6, "code": "missing_question", "message": "Question text is empty.",
                       "raw": { "question": "", "option_a": "yes", "option_b": "no", "correct": "A", "difficulty": "easy" } } ] }
```

### Attempts (students)

| Method | Path | Result | Errors |
| --- | --- | --- | --- |
| POST | `/api/quizzes/{id}/attempts/` | **201** new attempt, or **200** the attempt already in progress (resume). Never a second draw | 403, 404, 409 `quiz_not_open`, `max_attempts_reached` |
| GET | `/api/attempts/?quiz=` | **200** page of my attempts | 403 |
| GET | `/api/attempts/{id}/` | **200** in-progress shape, result shape or expired shape depending on status | 404 |
| POST | `/api/attempts/{id}/submit/` | **200** result | 400, 404, 409 `attempt_closed`, `attempt_expired` |

Start, in this order: expire the student's overdue IN_PROGRESS attempt if there is one (lazy expiry); if an IN_PROGRESS attempt is still open, return it (**200**, resume, no new draw); otherwise refuse with `quiz_not_open` if the quiz is not PUBLISHED, then with `max_attempts_reached` if the student already has `max_attempts` attempts, then draw the questions and create the attempt (**201**). Every attempt counts toward `max_attempts`, whatever its status (IN_PROGRESS, SUBMITTED or EXPIRED).

Start (and GET while IN_PROGRESS): no `is_correct` anywhere. `remaining_seconds = max(0, deadline_at - server_time)` and the frontend countdown must start from it, never from the browser clock alone.

```json
{ "id": 301, "quiz_id": 12, "status": "IN_PROGRESS",
  "started_at": "2026-12-20T10:00:00Z", "deadline_at": "2026-12-20T10:10:00Z",
  "server_time": "2026-12-20T10:00:07Z", "remaining_seconds": 593,
  "questions": [ { "id": 55, "position": 1, "text": "What does HTTP stand for?", "difficulty": "EASY",
                   "choices": [ { "id": 1, "text": "HyperText Transfer Protocol" }, { "id": 2, "text": "High Transfer Text Process" } ] } ] }
```

Submit body (a missing question counts as blank; `choice_id: null` is blank too):

```json
{ "answers": [ { "question_id": 55, "choice_id": 1 }, { "question_id": 56, "choice_id": null } ] }
```

Validation: every `question_id` must be one of the attempt's drawn questions, appear once, and every `choice_id` must belong to that question; otherwise 400.

Result shape (submit response and GET on a SUBMITTED attempt). Corrections are shown immediately:

```json
{ "id": 301, "quiz_id": 12, "status": "SUBMITTED", "score": "13.50", "max_score": "20.00",
  "correct_count": 7, "wrong_count": 2, "blank_count": 1,
  "started_at": "2026-12-20T10:00:00Z", "submitted_at": "2026-12-20T10:06:52Z", "time_taken_seconds": 412,
  "corrections": [ { "question_id": 55, "text": "What does HTTP stand for?", "selected_choice_id": 1,
                     "is_correct": true, "points": "2.00",
                     "choices": [ { "id": 1, "text": "HyperText Transfer Protocol", "is_correct": true },
                                  { "id": 2, "text": "High Transfer Text Process", "is_correct": false } ] } ] }
```

Expired shape: `{id, quiz_id, status: "EXPIRED", score: "0.00", max_score, started_at, deadline_at}` (no corrections).

### Leaderboard and results

| Method | Path | Who | Result | Errors |
| --- | --- | --- | --- | --- |
| GET | `/api/quizzes/{id}/leaderboard/?limit=` | any (quiz PUBLISHED or CLOSED) | **200** | 404 |
| GET | `/api/quizzes/{id}/results/?limit=` | owner | **200** | 403 (student), 404 |

Leaderboard: one row per student, using the student's **best SUBMITTED attempt**. Order: score descending, then `time_taken_seconds` ascending, then `submitted_at` ascending. `time_taken_seconds` = `submitted_at` − `started_at` in whole seconds. Rank = position (1-based, no shared ranks). `limit` default 50, max 100. `my_rank` is null for teachers and for students without a submitted attempt.

```json
{ "quiz_id": 12, "participants": 18, "average_score": "11.20", "best_score": "20.00", "my_rank": 4,
  "entries": [ { "rank": 1, "student": { "id": 9, "username": "amine" }, "score": "20.00",
                 "time_taken_seconds": 301, "submitted_at": "2026-12-20T10:05:01Z" } ] }
```

Results (teacher): `summary` counts all attempts; `per_question.correct_rate` = correct answers ÷ times the question was drawn in SUBMITTED attempts (blank counts as not correct, null if never drawn); `attempts` = most recent first, `limit` default 100.

```json
{ "summary": { "attempts_total": 25, "submitted": 20, "expired": 3, "in_progress": 2,
               "average_score": "11.20", "best_score": "20.00", "average_time_seconds": 350 },
  "per_question": [ { "question_id": 55, "text": "What does HTTP stand for?", "difficulty": "EASY", "times_drawn": 14, "correct_rate": 0.64 } ],
  "attempts": [ { "id": 301, "student": { "id": 9, "username": "amine" }, "status": "SUBMITTED",
                  "score": "13.50", "time_taken_seconds": 412, "started_at": "2026-12-20T10:00:00Z" } ] }
```

Query rules (no N+1): leaderboard and results use ORM aggregates plus `select_related` / `prefetch_related`; add a test with `assertNumQueries`.

## 6. Import formats and rules

Templates are static files in `frontend/public/templates/` (copy of `docs/sample_data/questions_template.csv`). Max file size 1 MiB, max 1000 data rows.

**CSV**: header `question,option_a,option_b,option_c,option_d,correct,difficulty` (case-insensitive, trimmed). Delimiter `,` or `;` detected from the header line. Decode UTF-8 (BOM allowed), fall back to cp1252, else 400 `invalid_encoding`. `option_c` and `option_d` may be empty (2 to 4 options). `correct` is a letter A to D.

**JSON**: an array of `{"question": str, "choices": [str, ...], "correct": "A".."D", "difficulty": str}`; `choices` has 2 to 4 entries.

Cleaning (silent): strip BOM, trim every cell, collapse inner whitespace, difficulty and `correct` case-insensitive, completely blank lines skipped and not counted.

Row validation, first failing rule wins, one `code` per rejected row. `row` = file line number for CSV (header is line 1), item number starting at 1 for JSON.

| Order | Code | Rule |
| --- | --- | --- |
| 1 | `malformed_row` | CSV row with more cells than the header; JSON item that is not an object, `choices` not a list, or more than 4 choices |
| 2 | `missing_question` | Empty question |
| 3 | `question_too_long` | More than 500 characters |
| 4 | `too_few_options` | Fewer than 2 non-empty options |
| 5 | `duplicate_options` | Two options equal ignoring case |
| 6 | `missing_correct` | `correct` empty or absent |
| 7 | `invalid_correct` | Not A to D, not a string, or it points to an empty option |
| 8 | `invalid_difficulty` | Not easy, medium or hard |
| 9 | `duplicate_question` | Same text ignoring case and spacing as an earlier accepted row of the file or an existing question of the quiz |

Whole-file errors (400, nothing imported): `unsupported_file_type`, `file_too_large`, `empty_file`, `invalid_encoding`, `invalid_json` (a JSON file that does not parse or whose top level is not an array), `missing_columns` (CSV header lacks a required column), `too_many_rows`.

Accepted rows are saved in one `transaction.atomic()` through the same service as manual question creation, so every imported question already has 2 to 4 choices and exactly one correct one.

Expected results on the sample files (use them as test fixtures):

| File | total_rows | imported | rejected |
| --- | --- | --- | --- |
| `docs/sample_data/questions_dirty.csv` | 16 | 6 | 10: `missing_question` 1, `too_few_options` 1, `duplicate_options` 1, `missing_correct` 1, `invalid_correct` 2, `invalid_difficulty` 1, `duplicate_question` 1, `malformed_row` 1, `question_too_long` 1 |
| `docs/sample_data/questions_dirty.json` | 9 | 3 | 6: `malformed_row` 2, `invalid_correct` 1, `missing_question` 1, `invalid_difficulty` 1, `duplicate_question` 1 |

**Open Trivia DB** (server side only, never from the browser): call the free API with `type=multiple`, a 5-second timeout (`OPENTDB_TIMEOUT_SECONDS`), the requested `amount`, optional `difficulty` and `category`. Check the Open Trivia DB documentation for the response codes and the text encoding (decode with `html.unescape` or request an explicit encoding), and note it limits requests per IP. Map `correct_answer` plus 3 `incorrect_answers` to 4 shuffled choices, `easy|medium|hard` to `EASY|MEDIUM|HARD`, and apply the same duplicate rule. If the call fails, times out or is rate limited: **503 `external_api_unavailable`**, nothing imported. If no question matches the filters: 400 `no_results`.

## 7. Environment variables

| Variable | Used by | Example / default |
| --- | --- | --- |
| `SECRET_KEY` | Django | long random string, never committed |
| `DEBUG` | Django | `False` in production |
| `ALLOWED_HOSTS` | Django | `quizarena-api.onrender.com,localhost` |
| `DATABASE_URL` | Django | Neon URL with `sslmode=require` |
| `CORS_ALLOWED_ORIGINS` | django-cors-headers | `https://quizarena.vercel.app,http://localhost:5173` |
| `CSRF_TRUSTED_ORIGINS` | Django | same Vercel URL |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS` | SimpleJWT | `60`, `7` |
| `TEACHER_INVITE_CODE` | register | any non-empty secret (a dev value goes in `.env.example`) |
| `ATTEMPT_NETWORK_MARGIN_SECONDS` | submit | `5` |
| `OPENTDB_TIMEOUT_SECONDS` | importer | `5` |
| `IMPORT_MAX_FILE_BYTES`, `IMPORT_MAX_ROWS` | importer | `1048576`, `1000` |
| `VITE_API_URL` | frontend | `https://quizarena-api.onrender.com/api` |
