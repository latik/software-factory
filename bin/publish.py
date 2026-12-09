#!/usr/bin/env python3
from __future__ import annotations

import os
import re
import subprocess
import sys

RELEASE = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
LEFT_OUT = {"specs", "tests", ".gitlab-ci.yml"}
BRANCH = "refs/heads/main"
IDENTITY = {"NAME": "software-factory", "EMAIL": "release@software-factory.invalid"}


class Refused(Exception):
    pass


def run(*args: str, stdin: bytes | None = None, env: dict[str, str] | None = None) -> tuple[int, bytes, bytes]:
    done = subprocess.run(["git", *args], input=stdin, capture_output=True, env=env)
    return done.returncode, done.stdout, done.stderr


def git(*args: str, stdin: bytes | None = None, env: dict[str, str] | None = None) -> str:
    code, out, err = run(*args, stdin=stdin, env=env)
    if code != 0:
        raise Refused("git " + " ".join(args) + ": " + err.decode().strip())
    return out.decode().rstrip("\n")


def released(tag: str) -> str:
    if not RELEASE.fullmatch(tag):
        raise Refused(f"{tag} is not a release tag vX.Y.Z")
    code, out, err = run("rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}")
    if code != 0:
        raise Refused(err.decode().strip() or f"{tag} is not a tag of this repository")
    return out.decode().strip()


def snapshot_tree(commit: str) -> str:
    _, listing, _ = run("ls-tree", "-z", commit + "^{tree}")
    kept = [entry for entry in listing.split(b"\0") if entry and entry.split(b"\t", 1)[1].decode() not in LEFT_OUT]
    return git("mktree", "-z", stdin=b"".join(entry + b"\0" for entry in kept))


def remote_refs(url: str, tag: str) -> dict[str, str]:
    listed = git("ls-remote", url, BRANCH, f"refs/tags/{tag}")
    refs = {}
    for line in listed.splitlines():
        sha, name = line.split("\t", 1)
        refs[name.removesuffix("^{}")] = sha
    return refs


def fetched(url: str, ref: str) -> str:
    git("fetch", "-q", "--no-tags", url, ref)
    return git("rev-parse", "FETCH_HEAD^{commit}")


def version(name: str) -> tuple[int, ...] | None:
    return tuple(int(part) for part in name[1:].split(".")) if RELEASE.fullmatch(name) else None


def published(tip: str, tag: str, tree: str) -> str | None:
    for line in git("log", "--first-parent", "--format=%H %s", tip).splitlines():
        sha, subject = line.split(" ", 1)
        if subject == tag and tree_of(sha) == tree:
            return sha
    return None


def tree_of(commit: str) -> str:
    return git("rev-parse", commit + "^{tree}")


def snapshot(tree: str, parent: str | None, tag: str, released_at: str) -> str:
    env = dict(os.environ)
    for who in ("AUTHOR", "COMMITTER"):
        for what, value in IDENTITY.items():
            env[f"GIT_{who}_{what}"] = value
        env[f"GIT_{who}_DATE"] = released_at
    return git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", tag, env=env)


def publish(tag: str, url: str) -> str:
    commit = released(tag)
    tree = snapshot_tree(commit)
    refs = remote_refs(url, tag)
    if f"refs/tags/{tag}" in refs:
        if tree_of(fetched(url, f"refs/tags/{tag}")) != tree:
            raise Refused(f"{url} holds {tag} with other files; a published release is never rewritten")
        return f"publish: {tag} is already on {url}"
    parent = fetched(url, BRANCH) if BRANCH in refs else None
    made = published(parent, tag, tree) if parent else None
    if made is None:
        latest = git("log", "-1", "--format=%s", parent) if parent else ""
        if parent and (version(latest) or ()) >= version(tag):
            raise Refused(f"{url} ends at {latest}, not older than {tag}; the showcase's main only moves forward")
        made = snapshot(tree, parent, tag, "@" + git("log", "-1", "--format=%ct", commit) + " +0000")
        git("push", "-q", url, f"{made}:{BRANCH}")
    git("push", "-q", url, f"{made}:refs/tags/{tag}")
    return f"publish: {tag} is on {url} as {made[:12]}"


def main() -> int:
    if len(sys.argv) != 3:
        sys.stderr.write("usage: publish.py <release tag> <showcase url>\n")
        return 2
    try:
        print(publish(sys.argv[1], sys.argv[2]))
    except Refused as refused:
        sys.stderr.write(f"publish: {sys.argv[1]}: {refused}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
