# Working agreement for AI agents in this repository

How the work runs is the factory's: `tools/factory/docs/` (`flow.md`,
`conventions.md`, `review.md`, `walks.md`, `constitution.md`) — read it first.

The constitution has two parts, both binding: the factory's,
`tools/factory/docs/constitution.md`, and this project's,
`.specify/memory/constitution.md`. The base branch and what each review pass
means here are in `.factory/review.md`.

Setup for a fresh clone: `git clone --recurse-submodules`, or
`git submodule update --init` after a clone or a `git worktree add`. The
factory is `tools/factory/`, a submodule pinned to a tag; its skills load
through the links in `.claude/skills/` and its guard through
`.claude/settings.json`. The project's declarations are `.factory/`.

## Stack profile

What the factory's `flow.md` leaves to the stack.

- **Where each step runs.** [[blank: where sessions, worktrees and pipelines run, and how a remote session reaches a new checkout]]
- **A worktree's stack.** [[blank: what a worktree needs before its gates run]]
- **The gates.** `.factory/check`, the same steps CI runs
  (`.github/workflows/gates.yml`).
- **Subagents.** [[blank: the targeted tests a subagent runs on what it touched]]
- **Walks.** [[blank: the command that prints each walk as row, kind and reason]]
- **Documents.** [[blank: the language the project's documents are written in]]
