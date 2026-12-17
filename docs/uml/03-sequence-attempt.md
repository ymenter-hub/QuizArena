# UML 3: Sequence diagram (start an attempt, then submit with the timer check)

The most important flow of the project: correct answers never leave the server before the attempt is closed, and the server alone decides whether a submission is on time.

![Sequence diagram: start and submit an attempt](img/03-sequence-attempt.svg)

Source: [src/03-sequence-attempt.puml](src/03-sequence-attempt.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

## How to read it

- Phase 1 is idempotent: pressing "Start" twice, or refreshing the page, returns the same attempt (`200`). The first call creates it (`201`).
- The order of checks in both phases follows the contract: 401, 403, 404, then 409 (state), then 400 (body). A late submission with a bad body gives `409 attempt_expired`.
- Late path: the `EXPIRED` status is committed **before** the 409 is returned. Raising an exception inside `transaction.atomic()` would roll the status change back.
- `SELECT ... FOR UPDATE` makes a double click on "Submit" safe: the second request waits, then sees `SUBMITTED` and gets `409 attempt_closed`.
- Overdue attempts are expired lazily (no cron on Render's free tier), also when the attempt is read with `GET` or listed.

## Where it lives in the code

| Step | Code |
| --- | --- |
| `start_attempt`, `expire_if_overdue`, `submit_attempt` | `attempts/services.py` |
| `draw_questions`, `compute_score`, `is_within_deadline` | pure functions, unit tests (TS2) |
| View, permissions, error mapping | `attempts/views.py`, one DRF exception handler |
| Integration tests of this flow | TS5 |
