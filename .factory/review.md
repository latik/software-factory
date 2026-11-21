# What a review looks at in this repository

The factory's `docs/review.md` gives the passes; this file gives what each one
means here. `full-review`, `ocr-review` and `codex-review` read it.

## Base

The base branch is `main`. Releases are tags on it; nothing at or below the
latest tag or the pushed `main` is rewritten, and `main` takes no forced push.

## Pass 1 · Constitution

Does the change name a project that installs the factory, or carry a project's
rule into a factory file (`docs/constitution.md`)? Does a gate start passing on
zero input?

## Pass 5 · Isolation and security

Does a script write outside the repository it was asked to change, follow a
link out of it, run a shell on text it read, or reach the network?

## Reviewers stay read-only

A verifier runs `python3 -m unittest tests.<module>` on what it checks, never
`tests/check.sh` against a working tree another session uses.

## Over-engineering reviewer

None.

## Report

In Russian.
