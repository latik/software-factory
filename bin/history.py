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

FIXUP = "fixup! "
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


def strip_fixup(subject: str) -> str:
    while subject.startswith(FIXUP):
        subject = subject[len(FIXUP):]
    return subject


def latest_release(rev: str) -> str | None:
    code, out = run("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", rev)
    return out.decode().strip() if code == 0 else None


def release_base(rev: str) -> str:
    tag = latest_release(rev)
    if tag:
        return git("rev-parse", tag + "^{commit}")
    return lines("rev-list", "--max-parents=0", rev)[-1]


def release_name(rev: str) -> str:
    return latest_release(rev) or "the root commit"


def history(rev_range: str) -> list[tuple[str, str]]:
    return [tuple(line.split("\t", 1)) for line in lines("log", "--reverse", "--topo-order", "--format=%H%x09%s", rev_range)]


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
            git("fetch", "-q", "--tags", "origin")
    failures = []
    base = release_base(tip)
    release = release_name(tip)
    seen: set[str] = set()
    below: set[str] | None = None
    for sha, subject in history(base + ".." + tip):
        if subject.startswith(FIXUP) and strip_fixup(subject) not in seen:
            if below is None:
                below = set(lines("log", "--format=%s", base))
            where = "is at or below " + release if strip_fixup(subject) in below else "names no commit"
            failures.append(short(sha) + ": its target " + where)
        seen.add(subject)
    for tag in lines("tag", "--points-at", tip, "--list", "v[0-9]*"):
        rev_range = tip
        if run("rev-parse", "-q", "--verify", tip + "^")[0] == 0 and latest_release(tip + "^"):
            rev_range = release_base(tip + "^") + ".." + tip
        for sha, subject in history(rev_range):
            if subject.startswith(FIXUP):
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
        while subject.startswith(FIXUP):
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
    base = release_base("HEAD")
    if is_ancestor(owner, base):
        above = [sha for sha, s in history(base + "..HEAD") if not s.startswith(FIXUP) and feature_of(s) == features[0]]
        if not above:
            raise Refused(short(owner) + " is at or below " + release_name("HEAD") + " and " + features[0] + " has no commit above it")
        owner = above[0]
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
        self.base = release_base(self.old)
        self.release = release_name(self.old)
        self.base_tree = git("rev-parse", self.base + "^{tree}")
        self.goal = git("rev-parse", self.old + "^{tree}")
        log = [line.split("\t", 2) for line in lines("log", "--reverse", "--topo-order", "--format=%H%x09%T%x09%s", self.base + ".." + self.old)]
        self.order = [sha for sha, _, _ in log]
        self.trees = [tree for _, tree, _ in log]
        self.subjects = {sha: subject for sha, _, subject in log}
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
        code, out = run("merge-tree", "--write-tree", "--no-messages", "--merge-base=" + commit + "^", self.carrier(onto), commit)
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

    def attempt(self, fix: str, target: str | None = None) -> str | None:
        subject = strip_fixup(self.subjects[fix])
        p = self.order.index(fix)
        if target is not None:
            q = self.order.index(target) if target in self.order[:p] else -1
        else:
            q = max((i for i in range(p) if self.subjects[self.order[i]] == subject), default=-1)
        if q < 0:
            return "its target is at or below " + self.release + " or names no commit"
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
            raw = run("cat-file", "commit", sha)[1]
            message = raw.split(b"\n\n", 1)[1] if b"\n\n" in raw else b""
            an, ae, ad, cn, ce, cd = git("log", "-1", "--date=raw", "--format=%an%x1f%ae%x1f%ad%x1f%cn%x1f%ce%x1f%cd", sha).split("\x1f")
            env = dict(os.environ, GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE=ad,
                       GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE=cd)
            parent = git("commit-tree", tree, "-p", parent, stdin=message, env=env)
        return parent

    def refuse_merges(self) -> None:
        if lines("rev-list", "--min-parents=2", self.base + ".." + self.old):
            raise Refused(self.base[:9] + ".." + self.branch + " holds a merge")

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
            if not subject.startswith(FIXUP):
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
                tip = self.move("fold: " + str(len(moved)) + " fixes above " + self.release)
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


def numbering_restart() -> tuple[str, str] | None:
    code, out = run("show", "HEAD:.factory/history-restart")
    tag = out.decode().strip() if code == 0 else ""
    if not tag:
        return None
    code, out = run("rev-parse", "-q", "--verify", "--end-of-options", tag + "^{commit}")
    if code == 0:
        return tag, out.decode().strip()
    release = latest_release("HEAD")
    added = git("log", "-1", "--diff-filter=A", "--format=%H", "HEAD", "--", ".factory/history-restart")
    if release and added and is_ancestor(added, release_base("HEAD")):
        raise Refused(".factory/history-restart names " + tag + ", which " + release + " carries but no tag is")
    return None


def project_lint() -> list[str]:
    code, out = run("rev-parse", "--show-toplevel")
    path = os.path.join(out.decode().strip(), ".factory/history-lint")
    return [path] if code == 0 and os.access(path, os.X_OK) else []


def main() -> int:
    parser = argparse.ArgumentParser(prog="history")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check").add_argument("tip", nargs="?", default="HEAD")
    commands.add_parser("fixup")
    commands.add_parser("fold").add_argument("branch", nargs="?")
    args = parser.parse_args()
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
            advice = ", so commit it under its own subject" if args.command == "fixup" and isinstance(refusal, Refused) else ""
            print(args.command + ": " + str(refusal) + "; nothing changed" + advice, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
