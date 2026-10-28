---
name: full-review
description: 'Full review of a worktree diff against the base branch, step 3 of the Implementation Flow — /code-review high, /factory:ocr-review, /factory:codex-review, a security review and an over-engineering review in parallel, the spec checked FR by FR, the mockup when the diff touches UI, one verifier over the union, one report. Use for any review of a branch: «ревью», «сделай ревью», «полное ревью», «проверь по спеке», or /factory:full-review. Optional args: spec number (042), base ref (default: the base `.factory/review.md` names). Trigger: /factory:full-review'
---

# Full review

Five reviewers, the spec and the mockup, one verifier, one report. Nothing goes outside the worktree: no push, no review note, no message, until the user asks.

`.factory/review.md` is the project's half of this skill: its base branch, what each pass means, what reviewers may not run, where the UI and the mockup are, the over-engineering reviewer, the report's language. Read it first; below, `<base>` is the base its § Base names, or the argument. The base never comes from a remote, so the review runs the same in a repository that has none. Without `.factory/review.md`, or with a `[[blank:` left in § Base, stop and say so: `python3 "$(.factory/release path)/bin/factory_check.py"` names what is missing.

## 0. Scope

Commit uncommitted work first: the reviewers, and the diff file below, read committed history, and the checkout is shared with other sessions.

In the worktree, with `W` its absolute path:

```bash
git -C $W log --oneline <base>..HEAD
git -C $W diff --stat <base>...HEAD
git -C $W status --short
git -C $W merge-base <base> HEAD
git -C $W diff <base>...HEAD > <scratchpad>/security.diff
```

The merge base is the commit the report names beside the base; the diff file is what the security reviewer reads.

Check the base as `/factory:ocr-review` step 1 does: a base rewritten in place makes a branch cut before the rewrite review the whole history. Rebase first if `git merge-base <base> HEAD` is not the commit the branch was cut from.

The spec: the argument, otherwise the `NNN` of the branch name (`042-topic` → `specs/042-*/`). A branch carrying several specs is checked against each `spec NNN |` subject in `git log <base>..HEAD`.

## 1. Launch in parallel (one message)

**`/code-review high`** on `<base>...HEAD` of the worktree.

**`/factory:codex-review`** — its steps 1–2, in the background, output to the scratchpad. It takes minutes; don't poll, the notification comes.

**Security** — a `general-purpose` Agent, in the background, given no hypotheses of mine: "Repository `$W`. Read `CLAUDE.md`, the factory's `docs/review.md` pass 5, `.factory/review.md` and `specs/<NNN-topic>/spec.md`. The change is the diff in `<scratchpad>/security.diff`. Apply the `security-review` skill's criteria to that file; do not let it compute a diff of its own, which reads the remote's default branch. READ-ONLY: no edits, and none of the tools `.factory/review.md` names. Return each finding with file:line, the attack (who sends what, what they reach) and severity." The project's focus is `.factory/review.md` § Pass 5.

**Over-engineering** — a `general-purpose` Agent, in the background, given the reviewer `.factory/review.md` names, applied to `git diff <base>...HEAD`, READ-ONLY, its list returned as is. It hunts only what can be deleted: reinvention, abstractions with one implementation, dead flexibility. Bugs are not its job. Without one named, skip it in one line.

## 2. While they run: OCR

`/factory:ocr-review` steps 1–3: preview, rules, batches, one subagent per batch in the background. Every `reviewable_files` entry ends reviewed or skipped with a reason; the coverage goes into the report.

## 3. Spec

`specs/<NNN-topic>/spec.md` is the ticket. Every FR, SC and acceptance scenario maps to the code that does it and the test that proves it:

| FR / SC | where (file:line, test) | ✅ / ⚠️ / ❌ |

Answers in the spec's Clarifications section count as requirements. Code no spec asks for is a row "out of scope" (`docs/review.md` pass 2); the idea goes to `specs/BACKLOG.md`, not into the change. A divergence from `plan.md` that `plan.md` or `research.md` doesn't record is a finding (pass 3). `/factory:speckit-converge` already found nothing unbuilt by this step, so a ❌ here is a converge miss, worth saying so.

## 4. Mockup (only when the diff touches UI)

UI is the paths `.factory/review.md` § UI names. Otherwise skip the step in one line.

The mockup is where `.factory/review.md` says it is; render it and look. Without it, say so in one line.

The spec beats the mockup. Code that follows the spec where the mockup differs is not a finding; it is a line "the mockup needs correcting".

## 5. Merge and verify

Reviewers produce false positives, Codex's repro claims included. So:

1. Merge the findings of `/code-review high`, OCR, Codex, security and the spec check; join duplicates and list every reviewer that found one in the source column: agreement is a signal.
2. Hand the union to one `general-purpose` verifier, adversarially against the worktree: CONFIRMED with a reachable scenario, REFUTED with the file:line that prevents it, PLAUSIBLE with what would settle it. A behaviour the spec or research explicitly accepts is REFUTED. A security finding is CONFIRMED only when its attack reproduces on HEAD. Tests as `.factory/review.md` allows a verifier, never the full suite.
3. Over-engineering findings stay apart from bugs. Check each against the code yourself and keep only the ones that cut code without cutting what the design requires: what `.factory/review.md` § What simplification keeps lists, and a layer the constitution names.

## 6. Act

Fix every CONFIRMED finding in the same change; a gap in the spec becomes a `tasks.md` amendment first. Simplification cuts are applied only when the user asks. In a stacked branch a fix folds into the commit that introduced the line.

## 7. Report

In the language `.factory/review.md` names, in this shape:

```
## Review <branch> → <base>  (<N> commits, <M> files)
Reviewed: base <base> @ <short merge base> · code-review high ✓ · codex ✓ · security ✓ · simplify ✓ · OCR <reviewed>/<total> · spec <NNN> (<k> FR, <s> SC) · mockup <screen | not UI | unavailable>

### Findings
| # | sev | file:line | what | source | status |

### Simplify
- file:line — what to remove → what replaces it

### Spec <NNN>: FR → code
| FR / SC | where | status |

### Mockup
- missing: …
- the mockup needs correcting: …

### Refuted
- <finding> (<source>): <why it is not a bug>
```

Security findings go into the same table, marked `sec` in "what". Confirmed first, then fixed, then plausible; refuted last and short. Add each reviewer's time and tokens, and what was left unfixed and why.
