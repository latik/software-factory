# Working agreement for AI agents in this repository

This repository is the factory: the spec-kit cycle, the reviews, the guard and
the gates that projects install as a release. How the work runs is `docs/`
(`flow.md`, `conventions.md`, `review.md`, `walks.md`, `constitution.md`) —
read it first. The factory runs its own cycle here: its specs live in
`specs/`, numbered from `001`, its decisions named by their branch,
`D-<topic>-1` (`docs/flow.md` § The cycle).

The constitution is `docs/constitution.md`; `.specify/memory/constitution.md`
adds nothing to it. The base branch and what each review pass means here are
in `.factory/review.md`.

The factory names no project that installs it: no product's name, path, domain
or rule enters a tracked file. A project takes a release by changing the one it
declares (`docs/flow.md` § The release); nothing here is changed from a
project.

## Stack profile

What `docs/flow.md` leaves to the stack.

- **Where each step runs.** On the session machine, in any clone of this
  repository. A Claude session starts there with `claude --plugin-dir .`, so its
  skills, guard and `SessionStart` note are the working tree's, offered as
  `/factory:<name>`. An Antigravity session loads the working tree through
  `.agents/` and `AGENTS.md`, with skills offered by name. A session not told
  at its start that it runs this working tree has neither the skills nor the
  guard. It says so before any step. CI is GitLab CI, `.gitlab-ci.yml`.
- **Where the repository lives.** `gitlab.com/latik/factory`, pushed over
  SSH as `git@gitlab.com:latik/factory.git`. It moved there on 04.11.2026,
  after GitHub's Git Operations incident failed a project's release clone three
  times that morning. A release tag `vX.Y.Z` pushed there runs the CI job
  `publish`. Its `bin/publish.py` adds the release to the public showcase,
  `github.com/latik/software-factory`, where the projects install it (015).
  The showcase holds one snapshot commit per release, without `specs/`,
  `tests/` and `.gitlab-ci.yml`, and nothing of the development. The former
  mirror, `github.com/latik/factory`, receives nothing after v3.5.1. It keeps
  the earlier releases for the projects that still declare it.
- **A worktree's stack.** None: `git worktree add .claude/worktrees/NNN-topic -b
  NNN-topic main`, and the gates run in it as they are.
- **The gates.** `.factory/check`, which runs `tests/check.sh`, the same steps
  CI runs.
- **Subagents.** `python3 -m unittest tests.<module>` on the modules they
  touched; `tests/check.sh` is the session's, once the change is whole.
- **Walks.** The factory keeps no test plan; a spec's exit criterion is walked
  by the session and reported to the owner.
- **Documents.** English; chat and review reports in Russian.
