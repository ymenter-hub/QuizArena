# UML 7 to 10: Sequence diagrams of the teacher flows and the leaderboard

The brief asks for one sequence diagram, and page 03 is it. These four are extra sequence diagrams for the other flows that carry business rules: the two imports, the publish and close transitions, and the leaderboard and results.

Every one of them is something the live audit can compare to the real code, so the fidelity pass (UML8) must cover them too. If the code and a diagram disagree and nobody can fix it in time, delete the diagram.

Edit the `.puml`, run `./docs/uml/render.sh`, commit the `.puml` and the `.svg` together.

---

## 7. Sequence: the teacher imports a file

![Sequence: teacher imports a file](img/07-sequence-teacher-import-file.svg)

Source: [src/07-sequence-teacher-import-file.puml](src/07-sequence-teacher-import-file.puml)

**How to read it**

- The checks run in the contract order: `401`, `403`, `404`, `409 quiz_locked`, then the whole-file `400` codes (`unsupported_file_type`, `file_too_large`, `empty_file`, `invalid_encoding`, `invalid_json`, `missing_columns`, `too_many_rows`).
- A bad **row** never fails the request. The loop sorts each row into "accepted" or "rejected with a code" (the nine row codes of the contract), and the answer is `201` with a report.
- The insert of all accepted rows runs in one `transaction.atomic()`.

**Code:** `imports/views.py`, `imports/services.py` (`normalize_row`, `validate_row`), tests TS3.

## 8. Sequence: the teacher imports from Open Trivia DB

![Sequence: teacher imports from Open Trivia DB](img/08-sequence-teacher-import-opentdb.svg)

Source: [src/08-sequence-teacher-import-opentdb.puml](src/08-sequence-teacher-import-opentdb.puml)

**How to read it**

- Only the Django server calls Open Trivia DB, never the browser, with a 5 second timeout. A timeout or an error gives `503 external_api_unavailable`.
- The category list is cached for 24 hours. An empty answer for the chosen filters gives `400 no_results`.
- Each question is cleaned with `html.unescape`, gets four shuffled choices, and goes through the same duplicate rule as the file import.

**Code:** `imports/services.py`, the OpenTDB client in the same app.

## 9. Sequence: publish, unpublish and close

![Sequence: publish and close](img/09-sequence-teacher-publish-close.svg)

Source: [src/09-sequence-teacher-publish-close.puml](src/09-sequence-teacher-publish-close.puml)

**How to read it**

- Publishing checks the state first (`409 invalid_status_transition`), then the content (`400 publish_blocked`, with `errors.problems` listing `not_enough_questions` or `no_draw_configured`).
- Unpublishing is refused with `409 quiz_has_attempts` once an attempt exists.
- Closing a quiz does **not** cancel attempts already in progress. They can still be submitted.
- The order of the two `409` checks when unpublishing is our reading of the contract. The contract does not fix it, so the fidelity pass must check what the code does.

**Code:** `quizzes/views.py`, `quizzes/services.py`.

## 10. Sequence: leaderboard and teacher results

![Sequence: leaderboard and results](img/10-sequence-leaderboard-results.svg)

Source: [src/10-sequence-leaderboard-results.puml](src/10-sequence-leaderboard-results.puml)

**How to read it**

- The leaderboard uses the best `SUBMITTED` attempt of each student. It exists only while the quiz is `PUBLISHED` or `CLOSED`, and is a `404` for everyone while it is a `DRAFT`.
- The results endpoint is owner-only: `403` for a student, `404` for a teacher who does not own the quiz. It first expires the overdue attempts with one bulk `UPDATE`, then computes the aggregates.

**Code:** `attempts/views.py`, `attempts/services.py`.
