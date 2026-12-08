#!/usr/bin/env python3
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "hooks"))

from guard import age, changed, common_dir, holders, read_records, safe, writers
from init import SPEC_DIR, WORKTREES, base_branch, base_ref, git, unlanded_numbers, unmerged

LINE_LIMIT = 800


def bounded(head, items, tail=""):
    if len(head) + sum(len(item) + 2 for item in items) - 2 + len(tail) <= LINE_LIMIT:
        return head + ", ".join(items) + tail
    shown, size = [], len(head) + len(tail)
    for item in items:
        grown = size + (2 if shown else 0) + len(item)
        if grown + len(f", and {len(items) - len(shown) - 1} more") > LINE_LIMIT:
            break
        shown.append(item)
        size = grown
    return head + ", ".join(shown) + (", and " if shown else "") + f"{len(items) - len(shown)} more" + tail


def folded(rel, view):
    if rel in view:
        return rel
    return next((folder for folder in view if folder.endswith("/") and rel.startswith(folder)), rel)


def registered(root):
    trees = []
    for line in git(root, "worktree", "list", "--porcelain").stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "worktree":
            trees.append({"path": os.path.realpath(value) if os.path.isdir(value) else value})
        elif trees and key:
            trees[-1][key] = value or True
    return [tree for tree in trees if "bare" not in tree]


def fetched(root, common):
    if not git(root, "remote").stdout.strip():
        return "this clone has no remote"
    try:
        return "the remotes were last fetched " + age(time.time() - os.path.getmtime(os.path.join(common, "FETCH_HEAD")))
    except OSError:
        return "the remotes were never fetched"


def last_commit(path):
    stamp = git(path, "log", "-1", "--format=%ct").stdout.strip()
    return "last commit " + age(time.time() - int(stamp)) if stamp else "no commit"


def worktree_lines(trees, live, views):
    heads = {}
    for tree in trees:
        if tree["path"] in live:
            heads.setdefault(tree.get("HEAD"), []).append(tree["path"])
    lines = ["Worktrees:"]
    for tree in trees:
        path = tree["path"]
        if path not in live:
            lines.append(f"- {path}: registered, its directory is gone")
            continue
        branch = tree.get("branch")
        parts = ["branch " + branch[len("refs/heads/"):] if isinstance(branch, str) else "detached",
                 last_commit(path)]
        same = [other for other in heads.get(tree.get("HEAD"), []) if other != path]
        count = f"{len({folded(rel, views[path]) for rel in live[path]})} uncommitted"
        head = f"- {path}: " + ", ".join(parts) + ", "
        lines.append(bounded(head + "the same commit as ", same, ", " + count) if same else head + count)
    return lines


def unregistered(main_root, trees):
    folder = os.path.join(main_root, WORKTREES)
    known = {tree["path"] for tree in trees}
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    lost = [os.path.join(folder, name) for name in names
            if os.path.isdir(os.path.join(folder, name)) and os.path.realpath(os.path.join(folder, name)) not in known]
    return [bounded("Not registered: ", lost)] if lost else []


def number_lines(root, ref, branches):
    base, held = unlanded_numbers(root, ref, branches)
    top = max((SPEC_DIR.match(path).group(1) for path in base), key=int, default=None)
    head = f"Spec numbers: the base holds {'up to ' + top if top else 'none'}; unlanded branches hold "
    hold = [f"{number} ({', '.join(sorted(held[number]))})" for number in sorted(held, key=int)]
    return [bounded(head, hold, ".") if hold else head + "none."]


def uncommitted_lines(records, trees, live, views, session):
    lines = ["Uncommitted, by the session that wrote them:"]
    for tree in trees:
        path = tree["path"]
        if path not in live:
            continue
        written = writers(records, path, set(live[path]))
        groups, nobody = {}, []
        for rel in live[path]:
            entries = written.get(rel)
            if not entries:
                nobody.append(rel)
                continue
            holding = holders(entries)
            if session and any(holder == safe(session) for *_, holder in holding):
                continue
            before = sorted({entry[-1] for entry in entries if entry not in holding})
            for when, *_, holder in holding:
                note = age(time.time() - when)
                if before:
                    note += f", session{'s' if len(before) > 1 else ''} {', '.join(before)} wrote it before"
                groups.setdefault(holder, []).append(f"{rel} ({note})")
        for holder in sorted(groups):
            lines.append(bounded(f"- session {holder} in {path}: ", sorted(groups[holder])))
        if nobody:
            lines.append(bounded(f"- no session in {path}: ", sorted({folded(rel, views[path]) for rel in nobody})))
    if len(lines) == 1:
        lines.append("- none")
    return lines


def main():
    arguments = sys.argv[1:]
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    if arguments[:1] == ["--session"] and len(arguments) > 1:
        session = arguments[1]
    top = git(os.getcwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        sys.stderr.write("board: not inside a git repository\n")
        sys.exit(1)
    here = os.path.realpath(top.stdout.strip())
    trees = registered(here)
    main_root = trees[0]["path"] if trees else here
    common = common_dir(here)
    base = base_branch(here)
    live = {tree["path"]: changed(tree["path"]) for tree in trees if os.path.isdir(tree["path"])}
    views = {path: set(changed(path, "normal")) for path in live}
    header = f"Session board of {main_root}, base {base or 'not named in .factory/review.md'}"
    lines = [header + (f", for session {session}" if session else "") + f"; {fetched(here, common)}."]
    lines += worktree_lines(trees, live, views)
    lines += unregistered(main_root, trees)
    ref = base_ref(here, base) if base else None
    if base and not ref:
        lines.append(f"The base {base} is not in this clone: no branch is judged unmerged.")
    lines += uncommitted_lines(read_records(common) if common else {}, trees, live, views, session)
    if ref:
        branches = unmerged(here, ref)
        remote = [branch for branch in branches if branch[2]]
        lines += number_lines(here, ref, branches)
        lines.append(f"Unmerged into {base} on the remotes ({len(remote)}):" if remote
                     else f"Unmerged into {base} on the remotes: none.")
        lines += [f"- {short}, last commit {age(time.time() - stamp)}" for _, short, _, stamp in remote]
    print("\n".join(lines))


if __name__ == "__main__":
    main()
