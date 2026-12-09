A specialised meta-framework and toolkit that implements the
[**Dark Software Factory**](https://addyosmani.com/blog/software-factories/) /
[**Specification-Driven Development (SDD)**](https://github.com/github/spec-kit/blob/main/spec-driven.md)
paradigm in agentic development for Claude Code and Antigravity, with
multi-model review via Codex.

The project solves a fundamental problem of agentic programming: **context
drift, uncontrolled hallucinations and the decay of the codebase** over long
autonomous sessions. The system moves the centre of gravity from generating
code to a strict specification and deterministic checks:

1. **The specification comes first:** Not a line of code without a
   specification (Principle I). The specification engine is an adapted fork of
   `github/spec-kit`.
2. **The product is isolated from the factory:** The factory holds no knowledge
   of any application domain. It installs as a versioned release and a Claude
   plugin. The constitution has two levels (Factory + Product), and a dedicated
   check keeps the names of the product's entities out of the factory's
   reusable code.
3. **Quality through automatic gates (Gates over Review):** The only mandatory
   criterion for a change to pass is green gates (Principle VIII). All key
   checks are written in pure Python 3 with the standard library alone, and
   they start instantly.
4. **Protection from the agent itself (Guards):** A hook intercepts every tool
   call. It protects the constitution from the agent's edits and forbids the
   removal of assertions. It rolls back changes to protected files that a Bash
   command makes around the file tools. The rules are declarative, and a
   project tunes them without touching the hook's code.
5. **An end-to-end cycle in isolated worktrees:** The stages follow one another
   without stops, and work in a `git worktree` rules out breaking the shared
   checkout.
6. **Multi-model consensus in review:** The review does not rely on one
   reviewer. It launches a parallel fan: open-code-review, OpenAI Codex (in a
   tightly restricted sandbox), Antigravity, a security agent and a
   simplification agent (the over-engineering hunter). One independent verifier
   settles what they found.

```mermaid
flowchart LR
    owner["Owner"] --> spec["Specification"]

    subgraph wt["Isolated worktree"]
        spec --> impl["Implementation"] --> review["Multi-model<br/>review"]
    end

    review --> gates["Gates"] --> land["Landing"]
    guard["Guard: watches every<br/>action of the agent"] -.-> wt

    classDef owner fill:#f1f5f9,stroke:#64748b,color:#0f172a
    classDef spec fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef impl fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef review fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    classDef gates fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef land fill:#16a34a,stroke:#166534,color:#ffffff
    classDef guard fill:#fee2e2,stroke:#dc2626,color:#7f1d1d

    class owner owner
    class spec spec
    class impl impl
    class review review
    class gates gates
    class land land
    class guard guard
    style wt fill:none,stroke:#94a3b8,stroke-dasharray:5 5
    linkStyle 5 stroke:#dc2626
```

## The cycle

```
worktree → specify → clarify → plan → tasks → analyze → apply its fixes → commit
→ implement → converge (until nothing is unbuilt) → full-review → fix → fold → land
```

[`docs/flow.md`](docs/flow.md) § The cycle says what each step does.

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
- `specs/`: the factory's own specs and `specs/BACKLOG.md`, on GitLab only.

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
session, so that Claude and Antigravity load the skills and guard. Then run
`/factory:speckit-constitution`.
`docs/flow.md` § The release says how a project takes a later release.

## Working on the factory

Start a Claude session in a clone of this repository with the working tree as
its plugin, or open the clone in Antigravity:

```bash
claude --plugin-dir .
```

Antigravity loads `.agents/` and `AGENTS.md` from the working tree
automatically. A session started without the plugin has neither the skills nor
the guard. The factory runs its own cycle here, as `CLAUDE.md` says.

The gates are the steps CI runs. They need `git`, `python3`, `perl`, `rsync`, `shellcheck` and `shfmt`:

```bash
.factory/check
```
