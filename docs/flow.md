# How the factory runs

The cycle, the worktree, the reviews and the history, for any project that
installs the factory. What is the project's is in its own `CLAUDE.md` under
"Stack profile" and in `.factory/`. That is its stack, its ports, its test runner
and its base branch.

## The cycle

```
worktree → specify → clarify → plan → tasks → analyze → apply its fixes → commit
→ implement → converge (until nothing is unbuilt) → full-review → fix → fold → land
```

- **One order.** A project runs `/factory:speckit-constitution` when it is set up —
  after `python3 <release>/bin/init.py` and its blanks — and again only to
  amend its constitution. Every feature's cycle starts with its worktree, as above.
- **The adoption is `1.0.0`.** The constitution init writes is unadopted at
  `0.1.0`, and filling a blank before the last raises nothing. The commit that
  fills its last blank adopts it and raises it to `1.0.0`.
  `bin/constitution_check.py` holds it to that, as it holds a constitution first
  committed with no blank. Until then the guard leaves it, like any protected
  file that still holds a blank, open to edit.
- **The gates run from set-up.** `.factory/check` runs the factory's gates
  over the whole project, then the stack's. The installing commit still holds
  blanks, which they refuse; the commit that fills the last one is the first
  they pass, before any code. Before the first code the stack's blank says it
  has none yet, since a stack's tools may refuse an empty project. The
  stack's gates join with the task that writes the first code.
- **Each repository counts its own.** Specs are numbered from `001`, counted in
  the repository's own `specs/` alone. A repository whose history already
  carries another sequence's subjects names in `.factory/history-restart` the
  tag its own count starts after. `bin/history.py fixup` refuses to aim at a
  commit at or below it.
- **A decision is named by its branch.** A decision taken on the branch
  `NNN-topic` is `D-topic-1`, then `D-topic-2`. The topic is the branch's name
  after its spec number, without the path before it. A topic is lowercase
  letters, digits and hyphens, and it does not end in a digit. A citation names
  the spec as well: `(011 D-decision-by-branch-1)`. A session starts no branch
  whose topic another branch of the spec on the board already has. So no two
  branches take one decision name, and a rebase renames no decision. A branch
  whose topic the spec's decisions on the base already hold counts on from the
  highest number under that topic. The decisions named before this rule keep
  their names, such as `(011 D-5)` and `(010 D-793)`.
- A spec starts from the owner's words ("let's write the spec", or a keyword the
  session offered). It names the intent it implements, or `none` with whose
  request and when.
- **The stages chain on by themselves.** A bare "go" carries no information;
  waiting for it costs the owner a round trip per stage. Stop only where the
  owner's answer changes what happens. Those places are a clarify question, a
  naming choice, a scope fork, or a destructive or outward step other than a push
  (§ History). At
  the end of a run, report what was done instead of offering the next stage.
- **Clarify asks one question per message**: short context, options with their
  consequences, a recommendation. Wait for the answer (one letter is enough),
  then ask the next. A wall of option tables is hard to answer on a phone and
  mixes decisions that depend on each other.
- **An analyze finding with a recommended fix is applied, not asked about.** A
  choice that changes a public text still gets its recommendation applied and
  said; the owner overrides if they want.
- During analyze, over-engineering is cut on sight.

## What a spec may and may not hold

- **No code without a spec.** Code that precedes its specification is parked:
  lifted onto a branch with a tag, the files its owning specs govern restored,
  the gates green again. It re-enters one feature at a time under a spec that
  asks for it. It is never retro-specified where it lies.
- **A fix amends the spec that owns the code.** A bug is fixed and folded into
  that spec's commit. Once that commit is on the pushed base, the fix is a new
  commit under the spec's number (§ History). A capability the spec should have covered is written into
  its `spec.md`, then analyze and implement run again. When the owner accepts
  built behaviour that an FR contradicts, the FR is rewritten, same spec, no new
  number. Anything genuinely new is one line in `specs/BACKLOG.md`.
- **`spec.md` is stack-free.** The specs, not the code, are the asset: they must
  be able to seed a rewrite on another stack. Framework names and language
  idioms belong in `plan.md`; a requirement that only makes sense for the
  current stack is flagged.
- **Every number has a source**: an FR or NFR id, a document section, or a
  measurement with its date. A limit repeated often enough leaks into tests and
  copy as if it were a requirement. NFRs are rewritten from measurements, never
  guessed; every pinned version can be defended.
- **Names are offered, not defended.** A new namespace, entity, field or
  variable gets two or three candidates, each with one line on what it implies
  for the next extension. A bare "`<name>` ?" from the owner means "offer
  better names". A rejected name is renamed across code, spec and docs in the
  originating commit.
- **A separation is proved against an empty repository**, never against a
  named second consumer. No spec, ADR, backlog line, doc or code names another
  project of the owner.

## The worktree

Every spec, every implement and every code change runs in its own worktree,
never in the main checkout. A change to the factory is made in the factory's own checkout,
never in a project, which runs an installed release it does not edit.

1. `git worktree add .claude/worktrees/<NNN-topic> -b <NNN-topic> <base>`, then
   work there. A `cd` does not carry between tool calls: set
   `W=<absolute worktree path>` and use `git -C $W`, `make -C $W` and absolute
   file paths. A stray write in the main checkout is someone else's breakage.
2. The worktree runs its own stack, as the project's stack profile says; its
   gates run there.
3. After converge finds nothing unbuilt, `/factory:full-review` runs on the worktree's
   diff against the base. Confirmed findings are fixed in the same change, a
   design finding only when the owner asks; the ones left are reported.
4. The spec's commit is the branch's first commit. Implement commits on top
   of it as `git commit --fixup=<spec commit>`. Nothing of the spec reaches
   the base before the landing, so the base is never rewritten (012 D-2).
5. Land: rebase the worktree on the base, fold it there with
   `bin/history.py fold <NNN-topic>`, and run the gates. Then
   `git merge --ff-only <NNN-topic>` from the main checkout and push the base
   (§ History). Afterwards tear the worktree's stack down,
   `git worktree remove` and `git branch -d <NNN-topic>`.

## The release

A project runs the release its `.claude/settings.json` declares as the `ref` of
the `factory` marketplace. Its sessions run it through the runtime's plugin. Its
gate command and CI run it through `.factory/release`, which reads the same `ref`.
The factory's releases come from its showcase,
`https://github.com/latik/software-factory`. It is a public repository with one
snapshot commit per release, so an install needs no credential.
`.factory/release install` installs it on a machine: a clone of the tag in the
factory's store, and the session's plugin at that tag. For Claude it installs
the project plugin; for Antigravity it writes `.agents/hooks.json` and
`.agents/skills.json` pointing to the clone. Where it finds neither `claude` nor Antigravity, as in CI, it installs
only the clone and says so. Taking a release is one
commit changing only `ref`, made by the owner, the settings being protected:
then `.factory/release install` and a restart of the sessions. The commit
carries the subject of the spec that needs the new release: `bin/history.py
fixup` would fold it into the spec that took a release last. A release the
project takes on its own, with no spec that needs it, has the subject
`factory | vX.Y.Z: <what changes for the project>`. The factory publishes a
release to the showcase before any project takes it.

The releases up to v3.5.1 stay at `https://github.com/latik/factory.git`, where
a project declared them, and they need the deploy key its CI holds. Taking
v4.0.0 or a later release from there changes the `url` to the showcase with
the `ref`, in the same commit. The CI's key step, its secret and its url
rewrite may go in that commit too.

A new project starts from a release cloned into the store
(`git clone --depth 1 --branch vX.Y.Z <url> <store>/vX.Y.Z`, the store being
`${XDG_DATA_HOME:-$HOME/.local/share}/factory`) and its
`python3 <store>/vX.Y.Z/bin/init.py`. The project runs init in its own git
repository. It then runs `.factory/release install` for the session's plugin
(004 D-30). It starts its sessions after the install, since a session runs the
plugin only once restarted (004 D-26). A project that still carries the factory
as `tools/factory` runs `python3 <store>/vX.Y.Z/bin/move.py` of a release that
has the move. It runs it in a terminal rather than through a session, whose
guard would put the protected settings back. It commits the move as taking that
release.
A project whose CI runs on a service of its own keeps that definition in place
of `.github/workflows/gates.yml`. It runs `.factory/release install`, then
`.factory/check`, with no credential. A project
whose tree is older than the comment gate names a tag of its own as `since` in
`.factory/comments.json`. The lines before it are debt in its backlog.

## The checkout is shared

The owner and other sessions edit, branch and rebase the same checkout while a
turn runs.

- **The session board says who is on what.** It lists each worktree with its
  branch and its uncommitted files, and the directories no registration names.
  It also lists the branches on the remotes not merged into the base. It groups
  the uncommitted files by the session that wrote them, and it lists the spec
  numbers that unlanded branches hold. Every session starts with it, and
  `python3 "$(.factory/release path)/bin/board.py"` prints it again. It reads the remotes as last
  fetched and fetches nothing. Read it before a rebase, a landing or a commit in
  the main checkout.
- **An uncommitted file keeps its author.** The guard records which session
  wrote each file last, by its tools or by its shell commands. A shell command
  counts in the worktree it starts in and in each worktree its text names by a
  path. It refuses another session's `git add`, `commit`, `restore`,
  `checkout`, `switch`, `stash`, `reset`, `clean`, `rebase`, `merge`, `pull`
  and `cherry-pick` that reach that file. The refusal names the session and the paths. The session
  that wrote the file frees it by committing or restoring it, and so does the
  owner, who has no record. `git reset --soft` stays open.
- Commit an edit as soon as its gate is green, before a long run. After a rebase
  that was not yours, check the tree holds the change (`git show HEAD:<path>`),
  not only that a message mentions it.
- Stage only the files this session touched, never `git add -A` in the main
  checkout. Re-read `git status` and `HEAD` before any rebase or commit. Never
  hold `.git/HEAD.lock` while waiting.
- Never `git commit --amend` on the base branch in the main checkout: another
  session may have landed between two of your commits. A follow-up is a branch
  of its own, landed as § The worktree says.
- To move history under someone else's uncommitted edits, do not stash. Rewrite
  in a temporary worktree, check the rewritten tip's tree, then
  `git reset --soft <tip>` in the main checkout.
- A spec-kit script is told the spec it works on:
  `SPECIFY_FEATURE_DIRECTORY=specs/NNN-…`, the spec the session is on. No
  shared pointer decides it, so two sessions on two specs never write into
  each other's.
- **A name a spec invents carries the spec's number.** A project declares in
  `.factory/names.json` each kind of name its specs invent in sequence. Its
  `kinds` list holds, for each kind, `name`, `files` (a glob) and `pattern`,
  whose group `spec` is where the number stands. The gates refuse a name of a declared kind that a branch adds
  without the number of a spec the branch changes.
- **A new spec takes a free number.** Take a number above the base's and above
  every number the board lists. The gates refuse a branch that adds a spec
  directory whose number the base holds under another name. At the rebase,
  rename yours rather than the other spec's.

## Subagents

A subagent that fixes code runs only the targeted tests of the classes it
touched or added, plus the static gates in full. The full suite runs once, at
the stack's tip after the rebase.

## History

- **One commit per landing of a spec**: `spec NNN | <sentence>`. Other subjects are
  `backlog | …`, `docs | …`, `adr NNNN | …` and `factory | vX.Y.Z: …`. The last
  is for a release taken on its own and the commit that installs the factory
  (§ The release). Scaffold and tooling with no spec fold into the root commit.
  The history tools fold into it while no release tag or pushed base holds it. A
  fix that makes its target's subject false is committed as
  `git commit --fixup=amend:<target>` with the new subject, and folds with
  it. A fix that spans several specs' code gets its own commit under the ADR
  it conforms to.
- **A fix folds into the commit that introduced its lines**, at once, while
  that commit is not on the pushed base. `bin/history.py fixup` picks the
  `git blame` owner above the latest `v*` tag and the pushed base, else the
  same spec's nearest commit above them. What does not fold is renamed
  `spec NNN | <sentence>`, never ported by hand. `bin/history.py fold` is for
  fixups made by hand. Both run a lint on every rewritten tree. It is the command
  the environment's `HISTORY_LINT` names, split into words and run without a
  shell. Otherwise it is the project's executable `.factory/history-lint`. It
  reads a tar of files on stdin. It exits 0 when they all parse, 1 with the names
  that do not on stdout, anything else when it cannot tell. A 1 that names none
  of the files it was given is a lint that cannot tell, and nothing folds. Init
  writes that contract into `.factory/history-lint` with one blank, an arm
  per kind of file the project parses. A lint that still holds the blank
  folds nothing. A project with nothing to parse deletes the blank's line,
  leaving no arm, or exports `HISTORY_LINT="sh -c 'cat >/dev/null'"`.
- **The latest release tag pins history.** Nothing at or below it is rewritten
  and no fixup aims there; before a fold, check `git tag --contains <target>`.
  A tag pins what it shares with the branch, a tag on a merge of the branch
  into another branch included.
  The gates run `bin/history.py check HEAD`. A fix aimed at or below the
  latest release or at no commit fails them, and so does a release tag over a
  pending fix.
- **The pushed base pins history too.** Each remote's copy of the base
  `.factory/review.md` names, `refs/remotes/<remote>/<base>`, pins what it
  shares with the branch, as a release tag does. A fix to a spec whose commit
  is on it is a new commit `spec NNN | <sentence>` on a branch of its own.
  The gates fail a fix whose target is on the pushed base and the fix is not
  (012 D-1, D-3).
- **Look before squashing**: count the spec's commits and answer in one word
  ("already one" / "N, squashing") — an earlier session may have done it.
- Rewrites keep a backup tag until the rewritten history is landed and
  pushed, then delete it.
- **No session trailer** in commit messages.
- **Push once the gates pass**, unasked: after a landing. Push the base with
  no force, `git push <remote> <base>`. A local commit that nothing pushes
  is one another session pins or rebases onto while the remote never sees it. A
  refused push means someone else moved the base: fetch, rebase the branch
  onto it, fold, run the gates again, land and push. A second refusal, or a
  remote change the session cannot place, goes to the owner and is never
  forced. A spec's branch pushed for a pipeline is pushed after a fold as
  `git push --force-with-lease=<branch>:<sha>`, where `<sha>` is the remote
  tip the session fetched. A push never stands in
  for a step the project keeps for its owner, such as a production deploy.

## Before every commit

Run the comment gate, then grep the one-liners it cannot see: comments
trailing code, and `#` comments in files `.factory/comments.json` does not
declare under `hash`. A cited source must hold the why — the gate checks the
form, not that the source exists. The same goes for code from subagents.

A commit that amends a constitution raises its `**Version:**` line in the same
commit. `bin/constitution_check.py <file>` holds every commit in the history
that touches the file to it, and needs the whole history, not a shallow clone.

## Reviews

`/factory:full-review` is the standing step before landing, even on a small fix. Its
reviewers find different things: one reviewer's per-file coverage and another's
cross-module scenarios rarely overlap. So all of them run, and one verifier
confirms the union. Over a security- or deploy-shaped fix of your own, run the
reviews again. Then run one verifier over the fixed code, with a numbered list of
what it must confirm. The owner may drop the review for one landing; the review
is then owed and run later.

Every couple of weeks the code is reviewed against the constitution and the
docs from scratch. The result is a numbered findings document that records and
does not decide. Findings are then fixed by number, in parallel sessions, under
the spec that owns the code. A decision a finding forces becomes an ADR. The
review is refreshed afterwards.

## A spec is closed by a person

Green gates do not close a spec; its exit criterion does, walked by a person
where a machine cannot (`walks.md`). Keep, per spec, what still needs a person:
plain steps with the scenario id in brackets, and what the logs already prove
apart from it. The steps say what to open, what to press and what should happen.
Offer the list after every deploy. Record a walk in the owning spec's `tasks.md`
the moment a person reports it. Before handing anyone a list, read the open tasks
and ask rather than assume an unrecorded walk is undone. A waiver from the
owner is written into `tasks.md` as waived.
