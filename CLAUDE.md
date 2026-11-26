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
  repository. A session starts there with `claude --plugin-dir .`, so its
  skills, guard and `SessionStart` note are the working tree's, offered as
  `/factory:<name>`. A session not told at its start that it runs this working
  tree has neither the skills nor the guard. It says so before any step. CI is
  GitLab CI, `.gitlab-ci.yml`.
- **Where the repository lives.** `gitlab.com/latik/factory`. GitLab pushes
  each ref to a mirror on GitHub, which runs nothing and takes no push of its
  own.
- **A worktree's stack.** None: `git worktree add .claude/worktrees/NNN-topic -b
  NNN-topic main`, and the gates run in it as they are.
- **The gates.** `.factory/check`, which runs `tests/check.sh`, the same steps
  CI runs.
- **Subagents.** `python3 -m unittest tests.<module>` on the modules they
  touched; `tests/check.sh` is the session's, once the change is whole.
- **Walks.** The factory keeps no test plan; a spec's exit criterion is walked
  by the session and reported to the owner.
- **Documents.** English; chat and review reports in Russian.
