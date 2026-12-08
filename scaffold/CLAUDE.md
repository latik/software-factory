# Working agreement for AI agents in this repository

How the work runs is the factory's: its `docs/` (`flow.md`, `conventions.md`,
`review.md`, `walks.md`, `constitution.md`) of the release
`.claude/settings.json` declares — read it first. The session is told where
they are when it starts; `.factory/release path` prints it too. A session that
was not told the factory's release when it started runs without the factory's
skills and guard: it says so before any step.

The constitution has two parts, both binding: the factory's `constitution.md`
and this project's, `.specify/memory/constitution.md`. The base branch and what
each review pass means here are in `.factory/review.md`.

The factory is installed, not carried: `.factory/release install` installs the
declared release for the gates and for Claude and Antigravity sessions. Claude
offers factory skills as `/factory:<name>`, and Antigravity offers them by
name (`AGENTS.md` includes this file). The project's declarations are
`.factory/`.

## Stack profile

What the factory's `flow.md` leaves to the stack.

- **Where each step runs.** [[blank: where sessions, worktrees and pipelines run, and how a remote session reaches a new checkout]]
- **A worktree's stack.** [[blank: what a worktree needs before its gates run]]
- **The gates.** `.factory/check`, the same steps CI runs
  (`.github/workflows/gates.yml`).
- **Subagents.** [[blank: the targeted tests a subagent runs on what it touched]]
- **Walks.** [[blank: the command that prints each walk as row, kind and reason]]
- **Documents.** [[blank: the language the project's documents are written in]]
