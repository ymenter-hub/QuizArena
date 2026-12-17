# UML 6: Deployment diagram

Where each part runs in production, and how the parts talk to each other. Everything uses free tiers with no credit card.

![Deployment diagram](img/06-deployment.svg)

Source: [src/06-deployment.puml](src/06-deployment.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

Deploys: Vercel and Render are connected to the GitHub repository and redeploy on every push to `main` (set up in DO3 and DO4). GitHub Actions only runs the checks (lint, tests, build) and deploys nothing. This is not drawn: the diagram shows runtime traffic only.

## Nodes and their configuration

| Node | Runs | Configuration (environment variables) |
| --- | --- | --- |
| Browser | React SPA, talks only to the API | `VITE_API_URL` is baked into the build on Vercel |
| Vercel | Static files of `frontend/dist` | `VITE_API_URL`; `vercel.json` rewrite so React Router paths do not return 404 on refresh |
| Render | `gunicorn config.wsgi`, static files through WhiteNoise | `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `TEACHER_INVITE_CODE`, `ATTEMPT_NETWORK_MARGIN_SECONDS`, `OPENTDB_TIMEOUT_SECONDS` |
| Neon | PostgreSQL | Connection string with `sslmode=require`; migrations run from the Render build |
| Open Trivia DB | Public API | None. Called only by the server, never by the browser |

## Constraints that shaped the design

- **Cold start.** Render's free service sleeps after 15 minutes without traffic, and an idle Neon database can also answer slowly. The frontend calls `GET /health/` on load and shows a waiting banner on the first slow request.
- **No disk, no cron.** Nothing is saved on Render's disk (uploaded files are parsed in memory) and there is no scheduled job, which is why attempt expiry is lazy.
- **Two origins.** The SPA (Vercel) and the API (Render) have different origins, so CORS and CSRF origins are limited to the Vercel URL and `localhost`.
- **Secrets.** All secrets live in the hosts' environment settings. The repository only contains `.env.example`.
- **CI.** The test job uses a throwaway Postgres service container, never the Neon database.

The step-by-step setup is in `docs/DEPLOYMENT.md` (DOC6).
