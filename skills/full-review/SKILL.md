---
name: full-review
description: 'Full review of a worktree diff against the base branch, step 3 of the Implementation Flow — /code-review high, /factory:ocr-review, /factory:codex-review, an Antigravity review, a security review, an over-engineering review and a design review in parallel, the spec checked FR by FR, the mockup when the diff touches UI, one verifier over the union, one report. Use for any review of a branch: «ревью», «сделай ревью», «полное ревью», «проверь по спеке», or /factory:full-review. Optional args: spec number (042), base ref (default: the base `.factory/review.md` names). Trigger: /factory:full-review'
---

# Full review

The reviewers of steps 1–2, the spec and the mockup, one verifier, one report. Nothing goes outside the worktree: no push, no review note, no message, until the user asks.

`.factory/review.md` is the project's half of this skill. It names the base branch, what each pass means and what reviewers may not run. It also names where the UI and the mockup are, the over-engineering reviewer and the report's language. Read it first; below, `<base>` is the base its § Base names, or the argument. The base never comes from a remote, so the review runs the same in a repository that has none. Without `.factory/review.md`, or with a `[[blank:` left in § Base, stop and say so: `python3 "$(.factory/release path)/bin/factory_check.py"` names what is missing.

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

Each reviewer is one record: how it runs, then its fields. **Header** is its mark in the report's `Reviewed:` line. **Section** is where its findings go. **Confirmed** is who confirms one and what that takes. **Act** is whether a confirmed one is fixed in the same change or waits for the user. Steps 5–7 read the records; a new reviewer is a new record.

**`/code-review high`** on `<base>...HEAD` of the worktree. Skip it in one line when the session runtime has no `/code-review` command.
- Header: `code-review high`
- Section: Findings.
- Confirmed: by the verifier, with a reachable scenario.
- Act: in the same change.

**`/factory:codex-review`** — its steps 1–2, in the background, output to the scratchpad. It takes minutes; don't poll, the notification comes.
- Header: `codex`
- Section: Findings.
- Confirmed: by the verifier, with a reachable scenario; its own repro claims are not evidence, the verifier reproduces them.
- Act: in the same change.

**Antigravity** — `agy`, the Antigravity CLI: a reviewer outside the Claude model family, on its own account. It runs in the background, output to the scratchpad. It takes minutes; don't poll, the notification comes.

```bash
A=$(mktemp -d <scratchpad>/agy.XXXXXX)
cp <scratchpad>/security.diff $A/branch.diff
cp $W/CLAUDE.md $W/.factory/review.md $A/
cd $A && agy --print-timeout 15m -p "Read ./CLAUDE.md and ./review.md: the project's agreement and what a review looks at in it. Read ./branch.diff and review only that diff. Find correctness bugs, isolation and security holes, and breaks of the agreement. Per finding: severity, file:line, the failure scenario. No style nits. Do not modify files." > <scratchpad>/agy-review.txt 2>&1
```

The folder is new for each run and holds those three files alone: started in the repository, `agy` walks the tree. `-p` reads no standard input, so the prompt names the diff as a file. The model is the one the settings of `agy` name. Where `agy` is not installed, refuses login, or the session runs in Antigravity, skip it in one line.
- Header: `agy`
- Section: Findings.
- Confirmed: by the verifier, with a reachable scenario; it states false findings with confidence, so the verifier reproduces each one.
- Act: in the same change.

**Security** — a read-only subagent, in the background, given no hypotheses of mine: "Repository `$W`. Read `CLAUDE.md`, the factory's `docs/review.md` pass 5, `.factory/review.md` and `specs/<NNN-topic>/spec.md`. The change is the diff in `<scratchpad>/security.diff`. Apply the `security-review` skill's criteria to that file; do not let it compute a diff of its own, which reads the remote's default branch. READ-ONLY: no edits, and none of the tools `.factory/review.md` names. Return each finding with file:line, the attack (who sends what, what they reach) and severity." The project's focus is `.factory/review.md` § Pass 5.
- Header: `security`
- Section: Findings, marked `sec` in "what".
- Confirmed: by the verifier, only when its attack reproduces on HEAD.
- Act: in the same change.

**Over-engineering** — a read-only subagent, in the background, given the reviewer `.factory/review.md` names, applied to `git diff <base>...HEAD`, READ-ONLY, its list returned as is. It hunts only what can be deleted: reinvention, abstractions with one implementation, dead flexibility. Bugs are not its job. Without one named, skip it in one line.
- Header: `simplify`
- Section: `### Simplify`, as `- file:line — what to remove → what replaces it`.
- Confirmed: by the session against the code, not the verifier. It is kept only when it cuts code without cutting what the design requires or a layer the constitution names. Where `.factory/review.md` has a § What simplification keeps, what it lists is not cut either.
- Act: only when the user asks.

**Design** — a read-only subagent, in the background, given no hypotheses of mine: "Repository `$W`; `<release>` is what `.factory/release path` prints there. Read `CLAUDE.md`, pass 8 of `<release>/docs/review.md`, `.factory/review.md`, `<release>/docs/constitution.md`, `.specify/memory/constitution.md` and `specs/<NNN-topic>/spec.md`. Apply pass 8 to `git diff <base>...HEAD`. READ-ONLY: no edits, and none of the tools `.factory/review.md` names. Return each finding with the responsibility, the element that holds it (file:line) and the element that should. Add the principles it cites and the change that costs more because of it. With none, say so in one line." The pass carries its criteria; the brief names none of them.
- Header: `design`
- Section: `### Design`, as `| # | file:line | responsibility → where it belongs | principles | the change it makes costlier | source | status |`; one that carries a failure scenario is a bug (`docs/review.md` pass 4) and goes to Findings.
- Confirmed: by the verifier, only when the change it names holds on HEAD: it touches the places the finding lists, and fewer after the move.
- Act: only when the user asks.

**Claude** — `claude`, the Claude Code CLI: a reviewer outside the Gemini model family, on its own account. It runs in the background, output to the scratchpad. It takes minutes; don't poll, the notification comes.

```bash
C=$(mktemp -d <scratchpad>/claude.XXXXXX)
cp <scratchpad>/security.diff $C/branch.diff
cp $W/CLAUDE.md $W/.factory/review.md $C/
cd $C && claude --restricted --tools Read -p "Read ./CLAUDE.md and ./review.md: the project's agreement and what a review looks at in it. Read ./branch.diff and review only that diff. Find correctness bugs, isolation and security holes, and breaks of the agreement. Per finding: severity, file:line, the failure scenario. No style nits. Do not modify files." > <scratchpad>/claude-review.txt 2>&1
```

Skip it in one line when the session runs in Claude Code, or when `claude` is not installed.
- Header: `claude`
- Section: Findings.
- Confirmed: by the verifier, with a reachable scenario.
- Act: in the same change.

## 2. While they run: OCR

**`/factory:ocr-review`** steps 1–3: preview, rules, batches, one subagent per batch in the background. Every `reviewable_files` entry ends reviewed or skipped with a reason.
- Header: `OCR <reviewed>/<total>`
- Section: Findings.
- Confirmed: by the verifier, with a reachable scenario.
- Act: in the same change.

## 3. Spec

`specs/<NNN-topic>/spec.md` is the ticket. Every FR, SC and acceptance scenario maps to the code that does it and the test that proves it:

| FR / SC | where (file:line, test) | ✅ / ⚠️ / ❌ |

Answers in the spec's Clarifications section count as requirements. Code no spec asks for is a row "out of scope" (`docs/review.md` pass 2); the idea goes to `specs/BACKLOG.md`, not into the change. A divergence from `plan.md` that `plan.md` or `research.md` doesn't record is a finding (pass 3). `/factory:speckit-converge` already found nothing unbuilt by this step, so a ❌ here is a converge miss, worth saying so.

## 4. Mockup (only when the diff touches UI)

UI is the paths `.factory/review.md` § UI names. Otherwise skip the step in one line.

The mockup is where `.factory/review.md` says it is; render it and look. Without it, say so in one line.

The spec beats the mockup. Code that follows the spec where the mockup differs is not a finding; it is a line "the mockup needs correcting".

## 5. Merge and verify

Reviewers produce false positives. So:

1. Merge the findings of every reviewer whose record has them confirmed by the verifier, and of the spec check. Join duplicates and list every reviewer that found one in the source column: agreement is a signal.
2. Hand the union to one read-only verifier, adversarially against the worktree. It returns CONFIRMED as the finding's record says, REFUTED with the file:line that prevents it, PLAUSIBLE with what would settle it. A behaviour the spec or research explicitly accepts is REFUTED. Tests as `.factory/review.md` allows a verifier, never the full suite.
3. Check yourself, against the code, the findings a record has the session confirm.
4. Each finding goes to the Section its record names, with its status. Where findings of two sections cover the same lines, both are shown side by side and reconciled before either is acted on.

## 6. Act

Fix every CONFIRMED finding whose record's Act is `in the same change`, and every one of the spec check. A gap in the spec becomes a `tasks.md` amendment first. Of the confirmed findings, the others are applied only when the user asks. In a stacked branch a fix folds into the commit that introduced the line.

## 7. Report

In the language `.factory/review.md` names, in this shape:

```
## Review <branch> → <base>  (<N> commits, <M> files)
Reviewed: base <base> @ <short merge base> · <the Header of each reviewer of steps 1–2, ✓ or skipped> · spec <NNN> (<k> FR, <s> SC) · mockup <screen | not UI | unavailable>

### Findings
| # | sev | file:line | what | source | status |

### <the Section of each record other than Findings, in the order of steps 1–2>

### Spec <NNN>: FR → code
| FR / SC | where | status |

### Mockup
- missing: …
- the mockup needs correcting: …

### Refuted
- <finding> (<source>): <why it is not a bug>
```

A section with no finding says so in one line. Confirmed first, then fixed, then plausible; refuted last and short. Add each reviewer's time and tokens, and what was left unfixed and why.
