# UML diagrams

Six UML diagrams, written as PlantUML text so they are versioned with the code (the brief accepts Mermaid or PlantUML). These six are the graded set. Diagrams 7 to 10 are four extra sequence diagrams for the teacher flows and the leaderboard.

| # | Diagram | Page | Source | Image |
| --- | --- | --- | --- | --- |
| 1 | Use case | [01-use-case.md](01-use-case.md) | [src/01-use-case.puml](src/01-use-case.puml) | `img/01-use-case.svg` |
| 2 | Class | [02-class-diagram.md](02-class-diagram.md) | [src/02-class-diagram.puml](src/02-class-diagram.puml) | `img/02-class-diagram.svg` |
| 3 | Sequence | [03-sequence-attempt.md](03-sequence-attempt.md) | [src/03-sequence-attempt.puml](src/03-sequence-attempt.puml) | `img/03-sequence-attempt.svg` |
| 4 | State (Attempt and Quiz) | [04-state-attempt.md](04-state-attempt.md) | [src/04-state-attempt.puml](src/04-state-attempt.puml), [src/04-state-quiz.puml](src/04-state-quiz.puml) | `img/04-state-*.svg` |
| 5 | Activity | [05-activity-import.md](05-activity-import.md) | [src/05-activity-import.puml](src/05-activity-import.puml) | `img/05-activity-import.svg` |
| 6 | Deployment | [06-deployment.md](06-deployment.md) | [src/06-deployment.puml](src/06-deployment.puml) | `img/06-deployment.svg` |
| 7 to 10 | Sequence (teacher flows, leaderboard) | [07-sequence-teacher-flows.md](07-sequence-teacher-flows.md) | [src/07-*.puml](src/) to [src/10-*.puml](src/) | `img/07-*.svg` to `img/10-*.svg` |

## Why the images are committed

GitHub shows Mermaid by itself but does **not** render PlantUML. So the `.puml` source and the `.svg` it produces are both committed, and the `.md` pages show the `.svg`. The rule for everyone:

> Change a diagram = edit the `.puml`, run `./docs/uml/render.sh`, commit the `.puml` and the `.svg` in the same commit.

A `.svg` that does not match its `.puml` is the one way these diagrams can lie, and the live audit checks the diagrams against the code, so look at the picture before you commit.

## One-time setup (all free)

1. Java 11 or newer: `winget install EclipseAdoptium.Temurin.21.JRE`
2. Graphviz (layout engine): `winget install Graphviz.Graphviz`. winget does not add it to the PATH, but `render.sh` looks for it in `C:\Program Files\Graphviz\bin` by itself. If it still says Graphviz is not found, run `ls "/c/Program Files/Graphviz/bin/dot.exe"` to see where it is, then `export PATH="$PATH:/c/Program Files/Graphviz/bin"` (or add that folder to the Windows PATH once, in the system environment variables).
3. `plantuml.jar`: download the latest release from https://github.com/plantuml/plantuml/releases and put it in this folder. It is git-ignored.

Then, from the repository root (Git Bash is fine on Windows):

```
./docs/uml/render.sh
```

The script stops with a message if a `.puml` file has a syntax error. PlantUML itself does not fail; it draws the error inside the image, so do not skip this check.

Optional: the VS Code extension "PlantUML" (jebbs) gives a live preview while you type. It also needs Java and Graphviz for a local preview.

## Rules for the diagrams

- `docs/API_CONTRACT.md` is the source of truth for names, status codes and rules. If a diagram and the contract disagree, fix the diagram or change the contract in a pull request, never only one of them.
- Do not add diagrams for plain CRUD or login. The brief wants the business core only.
- After the code exists, the fidelity pass (UML8) compares each diagram to the real code. Anything the code does not do is removed from the diagram.
