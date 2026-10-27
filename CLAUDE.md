# Working agreement for AI agents in this repository

Under a project's `tools/factory` this file is not the session's agreement:
the project's own `CLAUDE.md` is.

This repository is the factory: the spec-kit cycle, the reviews, the guard and
the gates that projects install as a pinned submodule. How the work runs is
`docs/` (`flow.md`, `conventions.md`, `review.md`, `walks.md`,
`constitution.md`) — read it first. The factory runs its own cycle here: its
specs live in `specs/`, numbered from `001`, its decisions from `D-1`.

The constitution is `docs/constitution.md`; `.specify/memory/constitution.md`
adds nothing to it. The base branch and what each review pass means here are
in `.factory/review.md`.

The factory names no project that installs it: no product's name, path, domain
or rule enters a tracked file. A project takes a release by moving its pin
(`docs/flow.md` § The pin); nothing here is changed from a project's submodule
checkout.

## Stack profile

What `docs/flow.md` leaves to the stack.

- **Where each step runs.** On the session machine, in
  `~/Dev/projects/factory`; Remote Control offers this checkout on its own.
  CI is GitHub Actions, `.github/workflows/gates.yml`.
- **A worktree's stack.** None: `git worktree add .claude/worktrees/NNN-topic -b
  NNN-topic main`, and the gates run in it as they are.
- **The gates.** `.factory/check`, which runs `tests/check.sh`, the same steps
  CI runs.
- **Subagents.** `python3 -m unittest tests.<module>` on the modules they
  touched; `tests/check.sh` is the session's, once the change is whole.
- **Walks.** The factory keeps no test plan; a spec's exit criterion is walked
  by the session and reported to the owner.
- **Documents.** English; chat and review reports in Russian.
