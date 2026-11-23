# factory

Spec-driven development for Claude Code sessions. The factory carries the
spec-kit cycle, the reviews, the guard and the gates. A project installs it as a
release and runs it unchanged.

## What it holds

- `skills/`: the cycle's steps and the reviews, offered as `/factory:<name>`.
  The `speckit-*` skills come from github/spec-kit.
- `hooks/`: the guard over each session's tool calls, and the note a session
  starts with.
- `bin/`: the gates, the history tools, the session board, `init.py` and
  `move.py`.
- `scaffold/`: the files `init.py` writes into a new project, each blank marked
  `[[blank: …]]`.
- `docs/`: how the work runs.
- `specs/`: the factory's own specs, and `specs/BACKLOG.md`.

## Read first

- [`docs/flow.md`](docs/flow.md): the cycle, the worktree, the release and the
  history.
- [`docs/conventions.md`](docs/conventions.md): the rules that gate every
  commit.
- [`docs/constitution.md`](docs/constitution.md): the principles that outrank any
  spec.
- [`docs/review.md`](docs/review.md): the review passes.
- [`docs/walks.md`](docs/walks.md): how a person closes a spec.

## A new project

Clone a release into the store, `${XDG_DATA_HOME:-$HOME/.local/share}/factory/vX.Y.Z`.
Then run its `init.py` inside the project's git repository. Replace `vX.Y.Z`
with the tag of the release:

```bash
python3 "${XDG_DATA_HOME:-$HOME/.local/share}/factory/vX.Y.Z/bin/init.py"
```

Fill the blanks init leaves. Run `.factory/release install` and restart the
session, so that it has the skills and the guard. Then run
`/factory:speckit-constitution`.
`docs/flow.md` § The release says how a project takes a later release.

## Working on the factory

Start a session in a clone of this repository with the working tree as its
plugin:

```bash
claude --plugin-dir .
```

A session started any other way has neither the skills nor the guard.
The factory runs its own cycle here, as `CLAUDE.md` says.

The gates are the steps CI runs. They need `git`, `python3`, `perl`, `rsync`, `shellcheck` and `shfmt`:

```bash
.factory/check
```
