# UML 1: Use case diagram

Actors, what they can do, and the boundary of the MVP. Source of truth for the rules: `docs/API_CONTRACT.md`.

![Use case diagram](img/01-use-case.svg)

Source: [src/01-use-case.puml](src/01-use-case.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

## How to read it

- Solid lines link an actor to a use case. Dashed arrows are `«include»`: the second use case is always part of the first one. The score and corrections come back with the submit response and can be read again with `GET /api/attempts/{id}/`, so "See score and corrections" is its own use case and not an `«extend»`.
- Open Trivia DB is an external actor (outside the boundary box) that only the import use case talks to, and only from the server.
- "Clean rows and build the import report" is shared by both imports. It is detailed in the activity diagram (UML 5).
- Leaderboard is open to both roles, only while the quiz is PUBLISHED or CLOSED.
- Out of the MVP boundary: email verification, password reset, admin role, groups, question reordering, true/false and multi-answer questions, late penalty, i18n.

## Where it lives in the code

| Use case | Endpoint (see the contract) |
| --- | --- |
| Register and log in | `/api/auth/register/`, `/login/`, `/refresh/`, `/me/` |
| Create and edit a quiz, publish, close | `/api/quizzes/`, `/publish/`, `/unpublish/`, `/close/` |
| Manage questions | `/api/quizzes/{id}/questions/` |
| Imports | `/api/quizzes/{id}/import/file/`, `/import/opentdb/`, `/imports/` |
| Start or resume, submit, score | `POST /api/quizzes/{id}/attempts/`, `POST /api/attempts/{id}/submit/`, `GET /api/attempts/{id}/` |
| Leaderboard, results | `/api/quizzes/{id}/leaderboard/`, `/results/` |
