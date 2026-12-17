# UML 4: State diagrams (Attempt, and Quiz)

The Attempt diagram is the required one: it shows the timer rule as guards on transitions. The Quiz diagram is included because the quiz lifecycle also gates what an attempt can do.

## Attempt

![State diagram of an Attempt](img/04-state-attempt.svg)

Source: [src/04-state-attempt.puml](src/04-state-attempt.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

### Allowed and forbidden transitions

| From | Event | Guard | To | Result |
| --- | --- | --- | --- | --- |
| (none) | start | quiz PUBLISHED, attempts used < `max_attempts` | IN_PROGRESS | 201 |
| IN_PROGRESS | start again | `now <= deadline_at + margin` | IN_PROGRESS (same attempt) | 200, no new draw |
| IN_PROGRESS | submit | `now <= deadline_at + margin`, answers valid | SUBMITTED | 200 result |
| IN_PROGRESS | submit | `now > deadline_at + margin` | EXPIRED | 409 `attempt_expired` |
| IN_PROGRESS | start, GET, results (lazy expiry) | `now > deadline_at + margin` | EXPIRED | the call continues as if the attempt were expired |
| SUBMITTED | submit | none | forbidden | 409 `attempt_closed` |
| EXPIRED | submit | none | forbidden | 409 `attempt_closed` |
| SUBMITTED or EXPIRED | any event | none | forbidden: both are final | |

Why lazy: Render's free tier has no cron job, so an abandoned attempt stays IN_PROGRESS in the database until something reads it. Every read path calls `expire_if_overdue(attempt, now)` first.

## Quiz

![State diagram of a Quiz](img/04-state-quiz.svg)

Source: [src/04-state-quiz.puml](src/04-state-quiz.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

| From | Event | Guard | To | Refused with |
| --- | --- | --- | --- | --- |
| DRAFT | publish | draw rule set and each difficulty has enough questions | PUBLISHED | 400 `publish_blocked` |
| PUBLISHED | unpublish | no attempt exists | DRAFT | 409 `quiz_has_attempts` |
| PUBLISHED | close | none | CLOSED | n/a |
| DRAFT | close | none | forbidden | 409 `invalid_status_transition` |
| CLOSED | any | none | forbidden: final | 409 `invalid_status_transition` |
| not DRAFT | edit questions, scoring or draw | none | forbidden | 409 `quiz_locked` (only `title` and `description` may change) |

## Where it lives in the code

- One pure function `can_transition(current_status, event)` per state machine, unit tested (TS2).
- The timer guard is `is_within_deadline(deadline_at, now, margin)`, also a pure function.
