#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys

FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SCAFFOLD = os.path.join(FACTORY, "scaffold")
BLANK = re.compile(r"\[\[blank:\s*(.*?)\]\]")
WORKTREES = ".claude/worktrees/"
STACK_PROFILE = re.compile(r"^## Stack profile\s*$", re.MULTILINE)
RELEASE = "[[release]]"
SETTINGS = ".claude/settings.json"
CI = ".github/workflows/gates.yml"
REVIEW = ".factory/review.md"
BASE_SECTION = re.compile(r"^## Base[ \t]*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
BASE_BRANCH = re.compile(r"The base branch is `?([^\s`]+?)`?\.?(?:\s|$)")
SPEC_DIR = re.compile(r"^specs/(\d+)-[^/]+")
NUMBER = re.compile(r"^(\d+)-")


def scaffold_paths(factory=FACTORY):
    scaffold = os.path.join(factory, "scaffold")
    if own_checkout(factory):
        listed = git(factory, "ls-files", "-z", "--", "scaffold").stdout.split("\0")
        return sorted(os.path.relpath(path, "scaffold") for path in listed if path)
    paths = []
    for directory, _, files in os.walk(scaffold):
        for name in files:
            paths.append(os.path.relpath(os.path.join(directory, name), scaffold))
    return sorted(paths)


def release(factory=FACTORY):
    with open(os.path.join(factory, ".claude-plugin/plugin.json"), encoding="utf-8") as handle:
        return "v" + json.load(handle)["version"]


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)


def base_branch(root):
    try:
        with open(os.path.join(root, REVIEW), encoding="utf-8") as handle:
            section = BASE_SECTION.search(handle.read())
    except (OSError, UnicodeDecodeError):
        return None
    if not section or BLANK.search(section.group(1)):
        return None
    found = BASE_BRANCH.search(section.group(1))
    return found.group(1) if found else None


def base_ref(root, base):
    found = [ref for ref in (base, "origin/" + base)
             if git(root, "rev-parse", "-q", "--verify", ref + "^{commit}").returncode == 0]
    if len(found) == 2 and git(root, "merge-base", "--is-ancestor", *found).returncode == 0:
        return found[1]
    return found[0] if found else None


def unmerged(root, ref):
    listed = git(root, "for-each-ref", f"--no-merged={ref}", "--format=%(refname)%09%(committerdate:unix)",
                 "refs/remotes", "refs/heads").stdout
    branches = []
    for line in listed.splitlines():
        name, _, stamp = line.partition("\t")
        if name.endswith("/HEAD"):
            continue
        remote = name.startswith("refs/remotes/")
        branches.append((name, name[len("refs/remotes/" if remote else "refs/heads/"):], remote, int(stamp or 0)))
    return branches


def spec_dirs(root, ref):
    listed = git(root, "ls-tree", "-d", "--name-only", ref, "specs/").stdout.splitlines()
    return {line for line in listed if SPEC_DIR.fullmatch(line)}


def unlanded_numbers(root, ref, branches):
    base = spec_dirs(root, ref)
    held = {}
    for name, short, _, _ in branches:
        numbers = {SPEC_DIR.match(path).group(1) for path in spec_dirs(root, name) - base}
        own = NUMBER.match(short.rsplit("/", 1)[-1])
        if own:
            numbers.add(own.group(1))
        for number in numbers:
            held.setdefault(number, set()).add(short)
    return base, held


def own_checkout(factory):
    toplevel = git(factory, "rev-parse", "--show-toplevel")
    return toplevel.returncode == 0 and os.path.realpath(toplevel.stdout.strip()) == os.path.realpath(factory)


def ignores_worktrees(root):
    found = git(root, "-c", f"core.excludesFile={os.devnull}", "check-ignore", "-v", WORKTREES + "x")
    source, _, rest = found.stdout.partition(":")
    pattern = rest.partition(":")[2]
    return (found.returncode == 0 and os.path.basename(source) == ".gitignore" and not os.path.isabs(source)
            and not pattern.startswith("!"))


def through_link(root, rel):
    parts = rel.split("/")[:-1]
    for depth in range(1, len(parts) + 1):
        parent = "/".join(parts[:depth])
        if os.path.islink(os.path.join(root, parent)):
            return parent
    return None


def links_into_factory(entry):
    if "tools/factory/" in os.readlink(entry):
        return True
    directory = os.path.realpath(entry)
    while directory != os.path.dirname(directory):
        try:
            with open(os.path.join(directory, ".claude-plugin/plugin.json"), encoding="utf-8") as handle:
                manifest = json.load(handle)
        except (OSError, ValueError, RecursionError):
            manifest = None
        if isinstance(manifest, dict) and manifest.get("name") == "factory":
            return True
        directory = os.path.dirname(directory)
    return False


def project_root():
    toplevel = git(os.getcwd(), "rev-parse", "--show-toplevel")
    if toplevel.returncode != 0:
        return None
    root = os.path.realpath(toplevel.stdout.strip())
    return None if root == FACTORY else root


def blanks(root, factory=FACTORY):
    found = []
    for rel in scaffold_paths(factory):
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for number, line in enumerate(text.splitlines(), 1):
            for match in BLANK.finditer(line):
                found.append((f"{rel}:{number}", match.group(1)))
        if rel == "CLAUDE.md" and not STACK_PROFILE.search(text):
            found.append(("CLAUDE.md", 'no "## Stack profile" heading'))
        if rel == ".gitignore" and not ignores_worktrees(root):
            found.append((".gitignore", f"{WORKTREES} is not ignored"))
    return found


def own_ci(root):
    found = [".gitlab-ci.yml"] if os.path.isfile(os.path.join(root, ".gitlab-ci.yml")) else []
    workflows = os.path.dirname(CI)
    if os.path.isdir(os.path.join(root, workflows)):
        for name in sorted(os.listdir(os.path.join(root, workflows))):
            rel = f"{workflows}/{name}"
            if name.endswith((".yml", ".yaml")) and rel != CI and os.path.isfile(os.path.join(root, rel)):
                found.append(rel)
    return found


def runs_gates(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return False
    return any(".factory/check" in re.split(r"(?:^|\s)#", line, maxsplit=1)[0] for line in lines)


def missing(root, factory=FACTORY):
    gated = any(runs_gates(root, rel) for rel in own_ci(root))
    return [rel for rel in scaffold_paths(factory)
            if not os.path.lexists(os.path.join(root, rel)) and not (rel == CI and gated)]


def fail(lines, rel, reason):
    for _, line in sorted(lines):
        print(line)
    sys.stderr.write(f"init: cannot write {rel}: {reason}\n")
    sys.exit(1)


def main():
    root = project_root()
    if root is None:
        sys.stderr.write("init: not inside a git repository other than the factory; nothing written\n")
        sys.exit(2)

    lines = []
    written = kept = 0
    for rel in scaffold_paths():
        target = os.path.join(root, rel)
        if os.path.lexists(target):
            lines.append((rel, f"kept  {rel}"))
            kept += 1
            continue
        link = through_link(root, rel)
        if link:
            fail(lines, rel, f"{link} is a link")
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(os.path.join(SCAFFOLD, rel), target)
            shutil.copymode(os.path.join(SCAFFOLD, rel), target)
            if rel == SETTINGS:
                with open(target, encoding="utf-8") as handle:
                    text = handle.read()
                with open(target, "w", encoding="utf-8") as handle:
                    handle.write(text.replace(RELEASE, release()))
        except OSError as error:
            fail(lines, rel, error)
        lines.append((rel, f"wrote {rel}"))
        written += 1

    for _, line in sorted(lines):
        print(line)
    found = blanks(root)
    for where, question in found:
        print(f"blank {where}: {question}")
    if written == 0:
        print(f"init: nothing to write, {len(found)} blanks")
    elif found:
        print(f"init: {written} written, {kept} kept, {len(found)} blanks; factory-check fails until every blank is filled")
    else:
        print(f"init: {written} written, {kept} kept, no blanks")


if __name__ == "__main__":
    main()
