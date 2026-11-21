#!/usr/bin/env python3
from __future__ import annotations

import argparse
import io
import os
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time

from init import base_branch

FIXUP = "fixup! "
AMEND = "amend! "
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
SYMBOL = re.compile(r"_|[a-z][A-Z]")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? ")
CARRIER = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
           for what, value in (("NAME", "history"), ("EMAIL", "history@localhost"), ("DATE", "@0 +0000"))}


class Refused(Exception):
    def __init__(self, message: str, changed: bool = False):
        super().__init__(message)
        self.changed = changed


def run(*args: str, stdin: bytes | None = None, env: dict[str, str] | None = None) -> tuple[int, bytes]:
    done = subprocess.run(["git", *args], input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    return done.returncode, done.stdout


def git(*args: str, stdin: bytes | None = None, env: dict[str, str] | None = None) -> str:
    code, out = run(*args, stdin=stdin, env=env)
    if code != 0:
        raise RuntimeError("git " + " ".join(args) + " exited " + str(code))
    return out.decode().rstrip("\n")


def lines(*args: str) -> list[str]:
    out = git(*args)
    return out.split("\n") if out else []


def feature_of(subject: str) -> str:
    return subject.split(" | ", 1)[0]


def is_fix(subject: str) -> bool:
    return subject.startswith((FIXUP, AMEND))


def strip_fixup(subject: str) -> str:
    while is_fix(subject):
        subject = subject.partition(" ")[2]
    return subject


def release_tags(holding_not: str | None = None) -> list[str]:
    tags = lines("tag", "--list", "--sort=-v:refname", "v[0-9]*")
    held = set(lines("tag", "--list", "--contains", holding_not, "v[0-9]*")) if holding_not else set()
    return [tag for tag in tags if tag not in held]


def released(rev: str) -> tuple[str, str] | None:
    # A release tagged where another branch merged this one carries what they share, though rev never reaches the tag (007 FR-1).
    latest = None
    for tag in release_tags():
        code, out = run("merge-base", tag + "^{commit}", rev)
        base = out.decode().strip()
        if code == 0 and (latest is None or (base != latest[1] and is_ancestor(latest[1], base))):
            latest = tag, base
    return latest


def landed(rev: str) -> tuple[str, str] | None:
    # Each remote's copy of the base pins what rev shares with it, as a release tag does (012 D-1).
    code, out = run("rev-parse", "--show-toplevel")
    base = base_branch(out.decode().strip()) if code == 0 else None
    remotes = lines("remote") if base else []
    branch = next((base[len(remote) + 1:] for remote in remotes if base.startswith(remote + "/")), base)
    latest = None
    for remote in remotes:
        code, out = run("merge-base", "refs/remotes/" + remote + "/" + branch, rev)
        if code == 0:
            latest = higher(latest, (remote + "/" + branch, out.decode().strip()))
    return latest


def higher(a: tuple[str, str] | None, b: tuple[str, str] | None) -> tuple[str, str] | None:
    if a is None or b is None:
        return a or b
    return b if b[1] != a[1] and is_ancestor(a[1], b[1]) else a


def unreleased(tip: str, pins: list[str]) -> list[tuple[str, str]]:
    # Every tag leaves out what it shares with tip, so two releases whose bases are unrelated both pin (007 D-50).
    return history(tip, *("^" + pin for pin in pins))


def above(base: str | None, tip: str) -> str:
    return base + ".." + tip if base else tip


def history(*revs: str) -> list[tuple[str, str]]:
    return [tuple(line.split("\t", 1)) for line in lines("log", "--reverse", "--topo-order", "--format=%H%x09%s", *revs, "--")]


def short(sha: str) -> str:
    return git("log", "-1", "--format=%h %s", sha)


def is_ancestor(a: str, b: str) -> bool:
    return run("merge-base", "--is-ancestor", a, b)[0] == 0


def nearest(rev: str, subject: str) -> str | None:
    for line in lines("log", "--format=%H%x09%s", rev):
        sha, s = line.split("\t", 1)
        if s == subject:
            return sha
    return None


def check(tip: str) -> int:
    if os.environ.get("CI"):
        if git("rev-parse", "--is-shallow-repository") == "true":
            git("fetch", "-q", "--unshallow", "--tags", "origin")
        else:
            run("fetch", "-q", "--tags", "origin")
    failures = []
    found = released(tip)
    release = found[0] if found else None
    pins = release_tags()
    restart = numbering_restart(tip)
    if restart and is_ancestor(restart[1], tip) and not (found and is_ancestor(restart[1], found[1])):
        release = restart[0]
        pins.append(restart[0])
    seen: set[str] = set()
    below: set[str] | None = None
    for sha, subject in unreleased(tip, pins):
        if is_fix(subject) and strip_fixup(subject) not in seen:
            if below is None:
                below = set(lines("log", "--format=%s", *pins, "--")) if release else set()
            where = "is at or below " + release if release and strip_fixup(subject) in below else "names no commit"
            failures.append(short(sha) + ": its target " + where)
        seen.add(subject)
    pushed = landed(tip)
    for sha, subject in history(tip, "^" + pushed[1]) if pushed else []:
        target = nearest(sha + "^", strip_fixup(subject)) if is_fix(subject) else None
        if target and is_ancestor(target, pushed[1]) and not any(failure.startswith(short(sha) + ":") for failure in failures):
            failures.append(short(sha) + ": its target is at or below " + pushed[0] + ", which is not rewritten")
    for tag in lines("tag", "--points-at", tip, "--list", "v[0-9]*"):
        for sha, subject in unreleased(tip, release_tags(holding_not=tip)):
            if is_fix(subject):
                failures.append(tag + " holds a pending fix, " + short(sha))
    for failure in failures:
        print(failure, file=sys.stderr)
    return 1 if failures else 0


def blamed_lines(path: str, new: str | None) -> list[str]:
    if git("ls-tree", "--format=%(objectmode)", "HEAD", "--", path) == "160000":
        return [git("log", "-1", "--format=%H", "HEAD", "--", path)]
    old_text = run("cat-file", "blob", "HEAD:" + path)[1]
    size = old_text.count(b"\n") + (0 if old_text.endswith(b"\n") or not old_text else 1)
    spans = []
    diff = lines("diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "-M", "HEAD", "--", path, *([new] if new else []))
    for line in diff:
        hunk = HUNK.match(line)
        if not hunk:
            continue
        start, count = int(hunk.group(1)), int(hunk.group(2) if hunk.group(2) is not None else 1)
        if count > 0:
            spans.append((start, start + count - 1))
        else:
            spans += [(n, n) for n in (start, start + 1) if 1 <= n <= size]
    if not spans:
        return []
    args = [arg for a, b in spans for arg in ("-L", str(a) + "," + str(b))]
    porcelain = lines("blame", "--porcelain", *args, "HEAD", "--", path)
    return sorted({line.split(" ", 1)[0] for line in porcelain if re.match(r"^[0-9a-f]{40} ", line)})


def fixup(lint: list[str]) -> int:
    if run("diff", "--cached", "--quiet")[0] == 0:
        print("fixup: nothing is staged", file=sys.stderr)
        return 1
    code, out = run("symbolic-ref", "--short", "-q", "HEAD")
    if code != 0:
        raise Refused("HEAD is detached")
    branch = out.decode().strip()
    entries = git("diff", "--cached", "--name-status", "-M", "-z", "HEAD").split("\0")
    owners: set[str] = set()
    i = 0
    while i < len(entries) and entries[i]:
        status = entries[i]
        if status[0] in "RC":
            path, new, i = entries[i + 1], entries[i + 2], i + 3
        else:
            path, new, i = entries[i + 1], None, i + 2
        if status[0] != "A":
            owners.update(blamed_lines(path, new))
    if not owners:
        raise Refused("the change writes no line that was there before")
    resolved = []
    for sha in owners:
        subject = git("log", "-1", "--format=%s", sha)
        while is_fix(subject):
            target = nearest(sha + "^", strip_fixup(subject))
            if target is None:
                raise Refused(short(sha) + " names no commit")
            sha, subject = target, git("log", "-1", "--format=%s", target)
        resolved.append((sha, subject))
    features = sorted({feature_of(subject) for _, subject in resolved})
    if len(features) > 1:
        raise Refused("the lines belong to " + ", ".join(features))
    owner = resolved[0][0]
    for sha, _ in resolved:
        if is_ancestor(owner, sha):
            owner = sha
    restart = numbering_restart()
    if restart:
        for sha, _ in resolved:
            if is_ancestor(sha, restart[1]):
                raise Refused(short(sha) + " is from before the numbering restarted at " + restart[0])
    holding = lines("tag", "--list", "--sort=-v:refname", "--contains", owner, "v[0-9]*")
    pushed = landed("HEAD")
    if pushed and is_ancestor(owner, pushed[1]) and not (holding and not is_ancestor(holding[0], pushed[1])):
        holding = [pushed[0]]
    if holding:
        release = holding[0]
        pins = release_tags() + ([pushed[1]] if pushed else [])
        later = [sha for sha, s in unreleased("HEAD", pins) if not is_fix(s) and feature_of(s) == features[0]]
        if not later:
            raise Refused(short(owner) + " is at or below " + release + " and " + features[0] + " has no commit above it")
        owner = later[0]
    Fold(branch, lint).refuse_merges()
    if subprocess.run(["git", "commit", "-q", "--fixup=" + owner]).returncode != 0:
        return 1
    fix = git("rev-parse", "HEAD")
    try:
        reason = Fold(branch, lint).fold_one(fix, owner)
    except (Refused, RuntimeError) as failure:
        reason = str(failure)
    if reason is not None:
        if git("rev-parse", "HEAD") != fix:
            raise Refused(branch + " moved while folding; the fix stays pending as " + short(fix), changed=True)
        git("reset", "-q", "--soft", "HEAD~1")
        raise Refused(short(owner) + " would not take it: " + reason)
    print("folded into " + short(owner))
    return 0


class Fold:
    def __init__(self, branch: str, lint: list[str]):
        self.branch = branch
        self.lint = lint
        self.old = git("rev-parse", "--verify", "refs/heads/" + branch)
        found = higher(released(self.old), landed(self.old))
        self.release, self.base = found if found else (None, None)
        restart = numbering_restart()
        if restart and is_ancestor(restart[1], self.old) and not (self.base and is_ancestor(restart[1], self.base)):
            self.release, self.base = restart
        self.empty_tree = git("hash-object", "-t", "tree", "-w", "--stdin", stdin=b"")
        self.base_tree = git("rev-parse", self.base + "^{tree}") if self.base else self.empty_tree
        self.goal = git("rev-parse", self.old + "^{tree}")
        log = [line.split("\t", 3) for line in lines("log", "--reverse", "--topo-order", "--format=%H%x09%T%x09%P%x09%s", above(self.base, self.old))]
        self.order = [sha for sha, _, _, _ in log]
        self.trees = [tree for _, tree, _, _ in log]
        self.roots = {sha for sha, _, parents, _ in log if not parents}
        self.subjects = {sha: subject for sha, _, _, subject in log}
        self.folded: dict[str, list[str]] = {}
        self.introduced: dict[str, set[str]] = {}
        self.parsed: set[str] = set()
        self.first = len(self.order)
        self.carriers: dict[str, str] = {}

    def carrier(self, tree: str) -> str:
        if tree not in self.carriers:
            self.carriers[tree] = git("commit-tree", tree, stdin=b"", env=dict(os.environ, **CARRIER))
        return self.carriers[tree]

    def apply(self, commit: str, onto: str) -> str | None:
        parent = self.carrier(self.empty_tree) if commit in self.roots else commit + "^"
        code, out = run("merge-tree", "--write-tree", "--no-messages", "--merge-base=" + parent, self.carrier(onto), commit)
        if code == 1:
            return None
        if code != 0:
            raise RuntimeError("git merge-tree exited " + str(code) + " at " + commit)
        return out.decode().split("\n", 1)[0]

    def replay(self, order: list[str], trees: list[str], folded: dict[str, list[str]], start: int) -> str | None:
        for i in range(start, len(order)):
            tree = self.apply(order[i], trees[i - 1] if i else self.base_tree)
            for fix in folded.get(order[i], []):
                tree = tree and self.apply(fix, tree)
            if tree is None:
                return "conflicts at " + short(order[i])
            trees[i] = tree
        return None

    def blobs(self, treeish: str, paths: list[str]) -> dict[str, str]:
        found = {}
        for line in lines("ls-tree", "-r", treeish, "--", *paths):
            meta, path = line.split("\t", 1)
            found[path] = meta.split()[2]
        return found

    def lint_blobs(self, named: dict[str, str]) -> list[str]:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            for name, blob in named.items():
                data = run("cat-file", "blob", blob)[1]
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        done = subprocess.run(self.lint, input=buffer.getvalue(), stdout=subprocess.PIPE)
        if done.returncode == 0:
            return []
        if done.returncode > 1:
            raise RuntimeError(" ".join(self.lint) + " could not parse (exit " + str(done.returncode) + ")")
        names = [name for name in done.stdout.decode(errors="replace").split() if name in named]
        if not names:
            raise RuntimeError(" ".join(self.lint) + " failed but named no file it was given")
        return names

    def parses(self, fix: str, order: list[str], trees: list[str], lo: int, hi: int) -> str | None:
        paths = lines("diff-tree", "--no-commit-id", "--name-only", "-r", fix)
        if not paths:
            return None
        named: dict[str, str] = {}
        where: dict[str, str] = {}
        before: dict[str, str] = {}
        for i in range(lo, hi + 1):
            original = self.blobs(order[i], paths)
            for path, blob in self.blobs(trees[i], paths).items():
                name = blob + os.path.splitext(path)[1]
                if blob == original.get(path) or blob in self.parsed or name in named:
                    continue
                named[name], where[name] = blob, path + " at " + short(order[i])
                if path in original:
                    before["before-" + name] = original[path]
        if not named:
            return None
        failed = self.lint_blobs(named)
        earlier = {b: before[b] for b in ("before-" + n for n in failed) if b in before}
        if earlier:
            excused = set(self.lint_blobs(earlier))
            failed = [name for name in failed if "before-" + name not in excused]
        if failed:
            return "does not parse once folded: " + where[failed[0]]
        self.parsed.update(named.values())
        return None

    def names_of(self, sha: str) -> set[str]:
        diff = run("show", "--format=", "--no-color", "--no-ext-diff", "-U0", sha, "--", ".", ":(exclude)*.md")[1].decode(errors="replace")
        added = [line[1:] for line in diff.split("\n") if line.startswith("+") and not line.startswith("+++ ")]
        return {name for line in added for name in NAME.findall(line) if SYMBOL.search(name)}

    def introduced_by(self, sha: str) -> set[str]:
        if sha not in self.introduced:
            names = self.names_of(sha)
            present: set[str] = set()
            if names:
                with tempfile.NamedTemporaryFile("w") as patterns:
                    patterns.write("\n".join(sorted(names)) + "\n")
                    patterns.flush()
                    out = run("grep", "-h", "-o", "-w", "-F", "-f", patterns.name, sha + "^", "--", ".")[1]
                    present = set(out.decode(errors="replace").split())
            self.introduced[sha] = names - present
        return self.introduced[sha]

    def moved_name(self, fix: str, lo: int, hi: int) -> str | None:
        uses = self.names_of(fix)
        for i in range(lo, hi + 1):
            hit = sorted(uses & self.introduced_by(self.order[i]))
            if hit:
                return "uses " + hit[0] + ", which " + short(self.order[i]) + " introduces"
        return None

    def message(self, sha: str) -> bytes:
        raw = run("cat-file", "commit", sha)[1]
        return raw.split(b"\n\n", 1)[1] if b"\n\n" in raw else b""

    def amended(self, fix: str) -> bytes | None:
        if not self.subjects[fix].startswith(AMEND):
            return None
        parts = self.message(fix).split(b"\n\n", 1)
        return parts[1] if len(parts) > 1 and parts[1].strip() else b""

    def attempt(self, fix: str, target: str | None = None) -> str | None:
        subject = strip_fixup(self.subjects[fix])
        p = self.order.index(fix)
        if target is not None:
            q = self.order.index(target) if target in self.order[:p] else -1
        else:
            q = max((i for i in range(p) if self.subjects[self.order[i]] == subject), default=-1)
        if q < 0:
            return ("its target is at or below " + self.release + " or names no commit") if self.release else "its target names no commit"
        if self.amended(fix) == b"":
            return "gives its target no message"
        order = self.order[:p] + self.order[p + 1:]
        trees = self.trees[:p] + self.trees[p + 1:]
        folded = {k: list(v) for k, v in self.folded.items()}
        folded.setdefault(order[q], []).append(fix)
        reason = self.replay(order, trees, folded, q)
        if reason is None and (trees[-1] if trees else self.base_tree) != self.goal:
            reason = "ends in a different tree"
        reason = reason or self.parses(fix, order, trees, q, p - 1) or self.moved_name(fix, q + 1, p - 1)
        if reason is None:
            self.order, self.trees, self.folded = order, trees, folded
            self.first = min(self.first, q)
        return reason

    def rebuild(self) -> str:
        parent = self.order[self.first - 1] if self.first else self.base
        for sha, tree in zip(self.order[self.first:], self.trees[self.first:]):
            message = self.message(sha)
            for fix in self.folded.get(sha, []):
                message = self.amended(fix) or message
            an, ae, ad, cn, ce, cd = git("log", "-1", "--date=raw", "--format=%an%x1f%ae%x1f%ad%x1f%cn%x1f%ce%x1f%cd", sha).split("\x1f")
            env = dict(os.environ, GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE=ad,
                       GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE=cd)
            parent = git("commit-tree", tree, *(["-p", parent] if parent else []), stdin=message, env=env)
        return parent

    def refuse_merges(self) -> None:
        if lines("rev-list", "--min-parents=2", above(self.base, self.old)):
            raise Refused(above(self.base and self.base[:9], self.branch) + " holds a merge")

    def move(self, message: str) -> str:
        tip = self.rebuild()
        if git("rev-parse", tip + "^{tree}") != self.goal:
            raise Refused("the rebuilt tip's tree differs")
        if run("update-ref", "-m", message, "refs/heads/" + self.branch, tip, self.old)[0] != 0:
            raise Refused(self.branch + " moved while folding")
        return tip

    def fold_one(self, fix: str, target: str) -> str | None:
        self.refuse_merges()
        reason = self.attempt(fix, target)
        if reason is None:
            self.move("fixup: folded " + fix[:9])
        return reason

    def run(self) -> int:
        self.refuse_merges()
        moved, stayed = [], []
        for sha, subject in list(self.subjects.items()):
            if not is_fix(subject):
                continue
            reason = self.attempt(sha)
            if reason is None:
                target = next(k for k, v in self.folded.items() if sha in v)
                moved.append(short(sha) + " → " + short(target))
            else:
                stayed.append(short(sha) + " — " + reason)
        tip = None
        if moved:
            backup = "backup/" + self.branch + "-before-fold-" + time.strftime("%Y%m%d-%H%M%S")
            git("tag", backup, self.old)
            try:
                tip = self.move("fold: " + str(len(moved)) + " fixes" + (" above " + self.release if self.release else ""))
            except Refused:
                git("tag", "-d", backup)
                raise
        for line in moved:
            print("folded  " + line)
        for line in stayed:
            print("stayed  " + line)
        if tip is None:
            print("fold: nothing folded; " + self.branch + " is where it was")
            return 0
        print("fold: " + self.branch + " " + self.old[:9] + " → " + tip[:9] + ", the old tip is " + backup)
        return 0


def numbering_restart(rev: str = "HEAD") -> tuple[str, str] | None:
    code, out = run("show", rev + ":.factory/history-restart")
    declared = [line.strip() for line in out.decode().splitlines()] if code == 0 else []
    tag = next((line for line in declared if line and not line.startswith("#")), "")
    if not tag:
        return None
    code, out = run("rev-parse", "-q", "--verify", "--end-of-options", tag + "^{commit}")
    if code == 0:
        return tag, out.decode().strip()
    found = released(rev)
    added = git("log", "-1", "--diff-filter=A", "--format=%H", rev, "--", ".factory/history-restart")
    if found and added and is_ancestor(added, found[1]):
        raise Refused(".factory/history-restart names " + tag + ", which " + found[0] + " carries but no tag is")
    return None


def project_lint() -> list[str]:
    code, out = run("rev-parse", "--show-toplevel")
    path = os.path.join(out.decode().strip(), ".factory/history-lint")
    if code != 0 or not os.access(path, os.X_OK):
        return []
    with open(path, "rb") as lint:
        if b"[[blank:" in lint.read():
            raise Refused(".factory/history-lint still holds a blank; fill it with how each kind of file the project parses is checked")
    return [path]


def main() -> int:
    parser = argparse.ArgumentParser(prog="history")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check").add_argument("tip", nargs="?", default="HEAD")
    commands.add_parser("fixup")
    commands.add_parser("fold").add_argument("branch", nargs="?")
    args = parser.parse_args()
    lint: list[str] = []
    try:
        if args.command == "check":
            return check(args.tip)
        lint = shlex.split(os.environ.get("HISTORY_LINT", "")) or project_lint()
        if not lint:
            raise Refused("HISTORY_LINT names no command that parses a tar of files")
        if args.command == "fixup":
            return fixup(lint)
        branch = args.branch
        if not branch:
            code, out = run("symbolic-ref", "--short", "-q", "HEAD")
            if code != 0:
                raise Refused("HEAD is detached; name the branch")
            branch = out.decode().strip()
        return Fold(branch, lint).run()
    except (Refused, RuntimeError) as refusal:
        if getattr(refusal, "changed", False):
            print(args.command + ": " + str(refusal), file=sys.stderr)
        else:
            advice = ", so commit it under its own subject" if args.command == "fixup" and lint and isinstance(refusal, Refused) else ""
            print(args.command + ": " + str(refusal) + "; nothing changed" + advice, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
