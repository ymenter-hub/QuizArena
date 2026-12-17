# UML 2: Class diagram (data model)

Blueprint for the Django models (`BE3`). Types are the Django field types; constraints that the database enforces are in the notes.

![Class diagram](img/02-class-diagram.svg)

Source: [src/02-class-diagram.puml](src/02-class-diagram.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

## Enumerations

The enumerations are drawn in their own box, without arrows: an attribute simply names its enum as its type. Each is a Django `TextChoices` in the app that owns it.

| Enum | Values | Used by |
| --- | --- | --- |
| `Role` | TEACHER, STUDENT | `User.role` |
| `QuizStatus` | DRAFT, PUBLISHED, CLOSED | `Quiz.status` |
| `Difficulty` | EASY, MEDIUM, HARD | `Question.difficulty`, `QuizDrawRule.difficulty` |
| `QuestionSource` | MANUAL, IMPORT, OPENTDB | `Question.source` |
| `AttemptStatus` | IN_PROGRESS, SUBMITTED, EXPIRED | `Attempt.status` |
| `ImportSource` | FILE_CSV, FILE_JSON, OPENTDB | `ImportReport.source` |

## How to read it

- A filled diamond (`*--`) is composition: the child cannot exist without its parent (delete the quiz, its draw rules and questions go too).
- `Quiz` owns its questions: there is no shared question bank.
- `Attempt` keeps its own copy of the drawn questions (`AttemptQuestion`), so editing or importing questions later cannot change an attempt in progress. A quiz with attempts is locked anyway.
- `Attempt.deadline_at` is stored, not computed, so a later change of `duration_seconds` cannot move a deadline.
- `ScoringService` and `ImportService` are modules of pure functions, not Django models. That is why they have no arrows: nothing owns them, views and tests just call them. They are what the unit tests (TS2, TS3) target.

## Where it lives in the code

| Diagram element | Code |
| --- | --- |
| `User`, `Role` | `accounts/models.py` (custom `AUTH_USER_MODEL`, set before the first migration) |
| `Quiz`, `QuizDrawRule`, `Question`, `Choice` | `quizzes/models.py` |
| `Attempt`, `AttemptQuestion`, `AttemptAnswer` | `attempts/models.py` |
| `ImportReport`, `ImportRowError` | `imports/models.py` |
| `ScoringService`, `ImportService` | `attempts/services.py`, `imports/services.py` |
