# Factory Constitution

Binding principles for every specification, plan and implementation in a
repository that installs the factory. `/factory:speckit-specify`,
`/factory:speckit-plan` and `/factory:speckit-analyze` are expected to check
their output against this file and
against the project's own constitution; a conflict blocks the work until the
constitution is amended.

Amendments require an explicit decision recorded in the factory's repository
and a version bump below.

The numbers are those of the single constitution this part was split from, so a
principle keeps its number wherever it is cited. The project's own part holds
the numbers missing here.

**Version:** 1.2.0 · **Ratified:** 2026-10-24 · **Last amended:** 2026-10-27 (D-32)

---

## I. Specification precedes code

No production code exists without a specification in `specs/`. A project runs
`/factory:speckit-constitution` when it is set up and again only to amend its
constitution; every feature runs `/factory:speckit-specify` →
`/factory:speckit-clarify` → `/factory:speckit-plan` → `/factory:speckit-tasks` →
`/factory:speckit-implement`, in the order
`flow.md` § The cycle gives. Hand-written code is
permitted and expected in early weeks, but it implements a spec that already
exists — it does not precede one.

A change that alters behaviour without a corresponding spec change is a defect,
regardless of test results.

## II. Intent describes outcomes, not implementation

Specifications state what becomes true for the people the product serves, plus
acceptance criteria and explicit boundaries ("what we deliberately do not do").
Technology choices, schema shapes and library names belong in `plan.md`, never
in `spec.md`.

## VIII. Quality is enforced by gates, not by review

Gates run in CI and are the only mandatory approval. Every escape found in
production becomes a new gate before it becomes a fix.

## IX. Comments are rare and English

Code carries no prose commentary. Where a comment is unavoidable it is one
line, in English, and explains why rather than what. See `conventions.md`
beside this file.

## X. Scope discipline

Anything not in the current feature specification is not built. Ideas with no
requester behind them go to `specs/BACKLOG.md`. A spec names whose request it
is and when it was made.
