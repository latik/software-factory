---
name: codex-review
description: 'Review a worktree diff with the OpenAI Codex CLI (`codex review`), a reviewer outside the Claude model family, confined to the repository. Runs inside /factory:full-review, step 3 of the Implementation Flow; its findings join the union the one verifier confirms. Trigger: /factory:codex-review'
---

# Codex review

Codex (`codex`, codex-cli, logged in through `~/.codex/auth.json`; model and effort come from `~/.codex/config.toml`) reviews on its own account, not Claude's tokens.

## 1. Confine

Its default sandbox is `workspace-write` with the whole disk readable, and it walks it. It runs `find .. -name AGENTS.md` across every sibling project, and `find /` and `find ~` when it looks for a tool. Every run gets a permission profile instead: the repository read-only, temp directories writable, and only what `git` and the project's scripts need besides. Sibling projects, `~/.ssh` and `~/.codex/auth.json` read as `Operation not permitted`. In the worktree:

```bash
perms="{\":minimal\"=\"read\", \":workspace_roots\"=\"read\", \":tmpdir\"=\"write\", \":slash_tmp\"=\"write\", \"$HOME/.gitconfig\"=\"read\", \"$(git config --global core.excludesfile)\"=\"read\", \"$(git rev-parse --path-format=absolute --git-common-dir)\"=\"read\"<, \"<path>\"=\"read\" for each path .factory/review.md § Codex names>}"
```

The git common dir is the main checkout's `.git`, outside a worktree's root. The paths `.factory/review.md` § Codex names are what the project's scripts read outside the repository. A new `Operation not permitted` in the output names the next path to add as `"read"`; never widen it to `$HOME`. `codex sandbox -c 'default_permissions="review"' -c "permissions.review.filesystem=$perms" -- /bin/bash -c '<probe>'` tries a path without a review.

## 2. Run

`<base>` is the base branch `.factory/review.md` names. Check it first, as `/factory:ocr-review` step 1 does. A base rewritten in place makes a branch cut before the rewrite review the whole history with `--base <base>`. If `git merge-base <base> HEAD` is not the commit the branch was cut from, rebase the branch onto the new `<base>` before reviewing.

In the background, output to the scratchpad:

```bash
codex review -c 'notify=[]' -c 'project_doc_fallback_filenames=["CLAUDE.md"]' -c 'default_permissions="review"' -c "permissions.review.filesystem=$perms" --base <base> > <scratchpad>/codex-review-<sha>.txt 2>&1
```

`--uncommitted` for uncommitted changes, `--commit <sha>` for one commit. A focus prompt (`codex review … "<what to look at>"`) cannot go with `--base`: codex-cli 0.164.0 refuses the pair, so a branch review runs without one. Codex reads `AGENTS.md` as the project's agreement and nothing else. `project_doc_fallback_filenames` makes it read `CLAUDE.md` where no `AGENTS.md` stands, so it judges the diff against the project's rules (D-54). `-c 'notify=[]'` keeps a `notify` hook in `config.toml`, if one is set, from running at every turn's end. The header must read `sandbox: custom permissions`; anything else means the profile was not applied.

## 3. Read

Everything after the last line that is exactly `codex` is the verdict; it is printed twice. Findings read `- [P1|P2|P3] <title> — <path>:<lines>` followed by a paragraph with the scenario. `ERROR codex_core::session: failed to record rollout items` lines are noise.

Report its time (`time` around the call) and finding count beside the other reviews.

## 4. Hand over

Each finding joins the union of `/factory:full-review` step 5 tagged `codex`, with its priority as severity (P1 high, P2 medium, P3 low). Codex's own repro claims are not evidence: the verifier reproduces them like any other finding.
