---
name: ocr-review
description: 'Review a worktree diff with alibaba/open-code-review in delegation mode — OCR picks the files and resolves `.opencodereview/rule.json`, parallel subagents review every file, one verifier confirms. Runs inside /factory:full-review, step 3 of the Implementation Flow. Trigger: /factory:ocr-review'
---

# OCR delegate review

OCR (`ocr`, `npm install -g @alibaba-group/open-code-review`) does the deterministic part; subagents do the review. No LLM key is needed.

## 1. Select

In the worktree, pick the mode by where the change is:

- uncommitted: `ocr delegate preview --format json`
- committed on the branch: `ocr delegate preview --from <base> --to HEAD --format json`. Here `<base>` is the SHA of `git merge-base <base branch> HEAD`, the base branch being the one `.factory/review.md` names. When only the latest commits are reviewed, it is the SHA before them

Check the base before previewing. A base branch rewritten in place (squashes, stripped trailers) shares only its root with a branch cut before the rewrite. The merge base falls to the root and the preview lists the whole repository. If `git merge-base <base branch> HEAD` is not the commit the branch was cut from, or `git rev-list --count <base>..HEAD` exceeds the branch's own commits, stop. Rebase the branch onto the new base (`git rebase --onto <base branch> <old base> <branch>`), confirm the tree matches, then preview. The preview's `reviewable_count` must be close to `git diff --name-only <base> HEAD | wc -l`.

Save the JSON to the scratchpad. Every `reviewable_files` entry must end reviewed or skipped with a reason.

## 2. Resolve and batch

`ocr delegate rule --format json <every reviewable path>` groups files by rule. Write each group's `rule` to its own file. Cut groups into batches of about 2300 changed lines (insertions + deletions from the preview); fold groups under 40 files into one mixed batch. Four to six batches cover a week's spec.

## 3. Review

One `general-purpose` subagent per batch, all launched in one message, in the background. Each gets this, with the paths filled in:

> You are the host agent of open-code-review in delegation mode. Repository: `<worktree>`. The change: `<git diff HEAD | git diff <base branch>...HEAD>`. Business context: `specs/<NNN-topic>/spec.md`, read as needed.
> READ-ONLY: never edit, stage, commit, stash or checkout; none of the tools `.factory/review.md` names.
> Read the batch file and its rule file(s). For each file: get its diff and review it against its rule, reading callers, contracts and config as needed. Mark it reviewed or skipped with a reason. Do not stop at the first finding. Precision over recall: drop likely false positives. Lines refer to the new file.
> Write `{"total_files", "reviewed_files", "skipped_files": [{path, reason}], "coverage_rate", "comments": [{path, start_line, end_line, category, severity, content}]}` to `<result path>` and reply with counts by severity and the coverage rate.

## 4. Verify

Under `/factory:full-review` the batches' findings join its union (its step 5), and the rest of this step does not run. Run alone, when every batch is back, merge their findings and drop duplicates. Give them to one `general-purpose` subagent to verify adversarially against the worktree. It returns CONFIRMED with a reachable scenario, REFUTED with the file:line that prevents it, or PLAUSIBLE with what would settle it. A behaviour the spec or research explicitly accepts is REFUTED.

## 5. Act

Fix every CONFIRMED finding in the same change (a gap in the spec becomes a `tasks.md` amendment first). Report coverage, tokens and time of both reviews, what was fixed, and what was left and why.
