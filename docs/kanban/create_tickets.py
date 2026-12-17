#!/usr/bin/env python3
"""Create the QuizArena Kanban tickets as GitHub issues, from tickets.csv.

Needs: Python 3.8+, the GitHub CLI (`gh`), and `gh auth login` done by someone who
has write access to the repo. Standard library only.

Typical use (run once, from the repo root, after PM1 and PM2 are done):

    python3 kanban/create_tickets.py --dry-run --repo OWNER/REPO
    python3 kanban/create_tickets.py --repo OWNER/REPO \\
        --start 2026-12-21 --project 1 --project-owner OWNER

What it does
  1. Creates the labels (area:*, week:*, team, critical-path, bonus).
  2. Creates two milestones, "Sprint 1 (W1-W2)" and "Sprint 2 (W3-W4)".
     --start is the Monday of Week 1; it only sets the milestone due dates.
  3. Creates one issue per ticket: "[BE6] Start-attempt endpoint with resume", with its
     window, estimate, definition of done, and the tickets that block it.
     Tickets start UNASSIGNED.
  4. Optionally adds every issue to a GitHub Project (--project, --project-owner).
     That needs the project scope: `gh auth refresh -s project`.

How the team takes work (pull, not push)
  - To take a ticket: open it, click "assign yourself" (or
    `gh issue edit NUMBER --add-assignee @me`), then move its card to "In progress".
  - Take tickets that are not blocked first, and critical-path tickets before the others.
  - Tickets labelled `team` (meetings, smoke test, ...) are for everyone: each member
    adds their name.
  - At most 2 tickets "In progress" per person. Keep your own total near 60 hours:
    add up the `hours` of your tickets in tickets.csv. Do not take everything easy.
  - Do not reassign someone else's ticket without telling them.

It is safe to run again: an issue whose "[TICKET]" prefix already exists is not
created twice, and dependency lists are refreshed.

Edit tickets.csv first if the team changes hours at the kickoff meeting. You may also
fill the `assignee` column with GitHub logins (comma separated) to create a ticket
already assigned; it is empty by default. Bonus tickets (BX1, BX2) are only created
with --with-bonus.
"""
import argparse
import csv
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

LABELS = {
    "area:pm": ("1d76db", "Project management, meetings and reports"),
    "area:design": ("5319e7", "API contract and UML diagrams"),
    "area:backend": ("0e8a16", "Django REST Framework API"),
    "area:frontend": ("fbca04", "React + Vite + Tailwind"),
    "area:tests": ("d93f0b", "pytest unit and integration tests"),
    "area:devops": ("006b75", "CI/CD, Render, Vercel, Neon"),
    "area:docs": ("c5def5", "README, ADR, DEPLOYMENT"),
    "area:defense": ("b60205", "Slides, notes and live-audit preparation"),
    "area:bonus": ("ededed", "Optional work"),
    "team": ("bfd4f2", "Everyone takes part: each member adds their name"),
    "week:1": ("f9f9f9", "Due at the end of Week 1"),
    "week:2": ("f9f9f9", "Due at the end of Week 2"),
    "week:3": ("f9f9f9", "Due at the end of Week 3"),
    "week:4": ("f9f9f9", "Due at the end of Week 4"),
    "critical-path": ("e11d21", "Blocks many other tickets: do not let it slip"),
    "bonus": ("ededed", "Optional: only when all core tickets and CI are green"),
}

MILESTONES = {
    "Sprint 1 (W1-W2)": ("Design, data model, auth, first deployment. Sprint 1 report at the end of Week 2.", 13),
    "Sprint 2 (W3-W4)": ("Quiz engine finished, import, tests, deployment, documentation, defense. Sprint 2 report at the end of Week 4.", 27),
}

CODE_AREAS = {"backend", "frontend", "tests", "devops", "bonus"}
DOC_AREAS = {"design", "docs"}

AREA_DOD = {
    "backend": [
        "Business logic lives in a service function, not in the view or serializer",
        "Tests added or updated (unit tests for pure logic, integration tests for endpoints)",
        "`docs/API_CONTRACT.md` updated in the same PR if an endpoint, status code or error code changed",
    ],
    "frontend": [
        "Loading state and error state on every API call",
        "Matches `docs/API_CONTRACT.md`: no endpoint or field invented",
    ],
    "tests": [
        "Each test fails when the rule it checks is broken on purpose",
        "Runs without the production database",
    ],
    "devops": [
        "Works on the live service or in CI, not only on your machine",
        "No secret in the repo; every new variable is in `.env.example` and in `docs/DEPLOYMENT.md`",
    ],
    "design": [
        "Source committed in `docs/` (Mermaid for diagrams) and renders correctly on GitHub",
        "Consistent with `docs/API_CONTRACT.md`",
    ],
    "docs": ["Committed in the repo (README or `docs/`)"],
    "pm": ["Result is visible in the repo, on the board or in the team notes"],
    "defense": ["Done by you personally: you must be able to explain it in the live audit"],
    "bonus": ["Only started when every core ticket is done and CI is green"],
}


def slug(text, limit=36):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if len(s) > limit:  # cut at a word boundary, not in the middle of a word
        s = s[:limit].rsplit("-", 1)[0]
    return s


class Runner:
    def __init__(self, repo, dry):
        self.repo, self.dry, self.fake = repo, dry, 0

    def gh(self, *args, stdin=None):
        cmd = ["gh", *args]
        if self.dry:
            print("  [dry-run] " + " ".join(shlex.quote(a) for a in cmd))
            return 0, "", ""
        # Always UTF-8: on Windows the default is cp1252, which cannot encode characters such as an arrow.
        r = subprocess.run(cmd, input=stdin, text=True, capture_output=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout, r.stderr

    def gh_retry(self, *args, stdin=None, tries=3):
        for attempt in range(tries):
            code, out, err = self.gh(*args, stdin=stdin)
            if code == 0 or "rate limit" not in err.lower():
                return code, out, err
            wait = 60 * (attempt + 1)
            print(f"  GitHub rate limit, waiting {wait} s ...")
            time.sleep(wait)
        return code, out, err


def read_tickets(path, with_bonus):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        if r["bonus"] and not with_bonus:
            continue
        r["assignees"] = [a.strip() for a in r["assignee"].split(",") if a.strip()]
        r["blockers"] = [b for b in r["blocked_by"].split(";") if b]
        out.append(r)
    ids = {r["ticket"] for r in out}
    for r in out:  # a skipped bonus ticket can never block a core one, but be safe
        r["blockers"] = [b for b in r["blockers"] if b in ids]
    return out


def issue_title(t):
    return f"[{t['ticket']}] {t['title']}"


def labels_for(t):
    labels = [f"area:{t['area']}", f"week:{t['end_week']}"]
    if t["everyone"]:
        labels.append("team")
    if t["critical_path"]:
        labels.append("critical-path")
    if t["bonus"]:
        labels.append("bonus")
    return labels


def build_body(t, numbers):
    if t["everyone"]:
        who = "Everyone: each member adds their name"
        est = f"{t['hours']} h each"
    else:
        who = "Nobody yet: assign yourself before you start"
        est = f"{t['hours']} h"
    lines = [
        f"**{t['task']}**: {t['description']}",
        "",
        "| Assignee | Window | Estimate | Sprint |",
        "| --- | --- | --- | --- |",
        f"| {who} | {t['window']} | {est} | {t['sprint']} |",
        "",
    ]
    if t["blockers"]:
        lines.append("### Blocked by")
        for b in t["blockers"]:
            lines.append(f"- #{numbers[b]}" if b in numbers else f"- {b}")
        lines.append("")
    lines.append("### Definition of done")
    area = t["area"]
    if area in CODE_AREAS:
        base = [
            f"Branch `feat/{t['ticket'].lower()}-{slug(t['title'])}` (or `fix/...`), small PR with a description you wrote yourself",
            "PR approved by another member (not the author) and CI green",
            "You ran it and can explain every line, including what your AI wrote",
            "No secret in the code, in the PR or in an AI prompt",
        ]
    elif area in DOC_AREAS:
        base = [
            f"Branch `docs/{t['ticket'].lower()}-{slug(t['title'])}`, PR approved by another member",
            "You can explain it in the live audit",
        ]
    else:
        base = []
    for item in base + AREA_DOD.get(area, []):
        lines.append(f"- [ ] {item}")
    if t["critical_path"]:
        lines += ["", "> Critical path: other tickets wait for this one. Tell the team early if it slips."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="OWNER/REPO")
    ap.add_argument("--csv", default=os.path.join(HERE, "tickets.csv"))
    ap.add_argument("--start", help="Monday of Week 1 (YYYY-MM-DD): sets milestone due dates")
    ap.add_argument("--project", type=int, help="GitHub Project number to add the issues to")
    ap.add_argument("--project-owner", help="owner (user or org) of that project")
    ap.add_argument("--with-bonus", action="store_true", help="also create the bonus tickets")
    ap.add_argument("--dry-run", action="store_true", help="print what would happen, change nothing")
    a = ap.parse_args()

    # Windows consoles default to cp1252; never crash on a title or error message with other characters.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if a.project and not a.project_owner:
        sys.exit("--project needs --project-owner")
    if a.start:
        try:
            start = datetime.date.fromisoformat(a.start)
        except ValueError:
            sys.exit("--start must be YYYY-MM-DD")
        if start.weekday() != 0:
            print(f"Note: {a.start} is not a Monday; due dates are start + 13 and + 27 days.")
    else:
        start = None

    tickets = read_tickets(a.csv, a.with_bonus)
    gh = Runner(a.repo, a.dry_run)

    if not a.dry_run:
        try:
            code, _, err = gh.gh("auth", "status")
        except FileNotFoundError:
            sys.exit("The GitHub CLI (gh) is not installed: https://cli.github.com")
        if code != 0:
            sys.exit("Not logged in: run `gh auth login` first.\n" + err)

    print(f"{len(tickets)} tickets, repo {a.repo}" + (" (dry run)" if a.dry_run else ""))

    # 1. labels
    print("Labels ...")
    for name, (color, desc) in LABELS.items():
        code, _, err = gh.gh("label", "create", name, "--repo", a.repo, "--color", color,
                             "--description", desc, "--force")
        if code != 0:
            sys.exit(f"Could not create label {name}: {err}")

    # 2. milestones
    print("Milestones ...")
    existing_ms = set()
    if not a.dry_run:
        code, out, err = gh.gh("api", f"repos/{a.repo}/milestones?state=all&per_page=100")
        if code != 0:
            sys.exit(f"Could not list milestones: {err}")
        existing_ms = {m["title"] for m in json.loads(out or "[]")}
    for title, (desc, offset) in MILESTONES.items():
        if title in existing_ms:
            continue
        args = ["api", f"repos/{a.repo}/milestones", "--method", "POST", "-f", f"title={title}", "-f", f"description={desc}"]
        if start:
            due = start + datetime.timedelta(days=offset)
            args += ["-f", f"due_on={due.isoformat()}T23:59:59Z"]
        code, _, err = gh.gh(*args)
        if code != 0:
            sys.exit(f"Could not create milestone {title}: {err}")

    # 3. issues
    print("Issues ...")
    numbers, urls, bodies = {}, {}, {}
    if not a.dry_run:
        code, out, err = gh.gh("issue", "list", "--repo", a.repo, "--state", "all", "--limit", "1000",
                               "--json", "number,title,body,url")
        if code != 0:
            sys.exit(f"Could not list issues: {err}")
        for i in json.loads(out or "[]"):
            m = re.match(r"\[([A-Za-z0-9-]+)\] ", i["title"])
            if m:
                numbers[m.group(1)] = i["number"]
                urls[m.group(1)] = i["url"]
                bodies[m.group(1)] = i["body"] or ""
    created = []
    for t in tickets:
        key = t["ticket"]
        if key in numbers:
            continue
        assignees = t["assignees"]  # empty unless the CSV's assignee column was filled
        base = ["issue", "create", "--repo", a.repo, "--title", issue_title(t), "--body-file", "-",
                "--milestone", t["sprint"]]
        for l in labels_for(t):
            base += ["--label", l]
        body = build_body(t, {})  # real numbers are added in the second pass
        args = base + [x for u in assignees for x in ("--assignee", u)]
        code, out, err = gh.gh_retry(*args, stdin=body)
        if code != 0 and assignees and "assign" in err.lower():
            print(f"  ! {key}: could not assign {assignees} (are they collaborators?), created unassigned")
            code, out, err = gh.gh_retry(*base, stdin=body)
        if code != 0:
            print(f"  ! {key}: FAILED: {err.strip()}")
            continue
        if a.dry_run:
            gh.fake += 1
            numbers[key], urls[key] = gh.fake, f"https://github.com/{a.repo}/issues/{gh.fake}"
        else:
            url = out.strip().splitlines()[-1]
            numbers[key], urls[key] = int(url.rsplit("/", 1)[1]), url
            time.sleep(1.0)  # stay under GitHub's secondary rate limit
        bodies[key] = body
        created.append(key)
        print(f"  #{numbers[key]:<4} {issue_title(t)}")

    # 4. second pass: dependency links (needs the issue numbers)
    print("Dependencies ...")
    edited = 0
    for t in tickets:
        key = t["ticket"]
        if key not in numbers or not t["blockers"]:
            continue
        body = build_body(t, numbers)
        if body.strip() == bodies.get(key, "").strip():
            continue
        code, _, err = gh.gh_retry("issue", "edit", str(numbers[key]), "--repo", a.repo, "--body-file", "-", stdin=body)
        if code != 0:
            print(f"  ! {key}: could not add dependencies: {err.strip()}")
        else:
            edited += 1
            if not a.dry_run:
                time.sleep(0.5)
    print(f"  {edited} issues updated with 'Blocked by' links")

    # 5. project
    if a.project:
        print("Project ...")
        warned = False
        # Every ticket, not only the ones created in this run: an earlier run may have stopped before this step.
        # Adding an issue that is already on the project is harmless.
        for key in [t["ticket"] for t in tickets if t["ticket"] in urls]:
            code, _, err = gh.gh("project", "item-add", str(a.project), "--owner", a.project_owner, "--url", urls[key])
            if code != 0 and not warned:
                warned = True
                print("  ! could not add to the project. If the error mentions a scope, run: gh auth refresh -s project\n  " + err.strip())
            elif code == 0 and not a.dry_run:
                time.sleep(0.3)

    print(f"Done: {len(created)} created, {len(tickets) - len(created)} already existed or failed.")


if __name__ == "__main__":
    main()
