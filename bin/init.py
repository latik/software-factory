#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys

FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SCAFFOLD = os.path.join(FACTORY, "scaffold")
SKILLS = os.path.join(FACTORY, "skills")
BLANK = re.compile(r"\[\[blank:\s*(.*?)\]\]")
WORKTREES = ".claude/worktrees/"
STACK_PROFILE = re.compile(r"^## Stack profile\s*$", re.MULTILINE)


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


def skill_names(factory=FACTORY):
    skills = os.path.join(factory, "skills")
    if not os.path.isdir(skills):
        return []
    return sorted(name for name in os.listdir(skills) if os.path.isdir(os.path.join(skills, name)))


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)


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


def project_root():
    superproject = git(FACTORY, "rev-parse", "--show-superproject-working-tree")
    if superproject.returncode == 0 and superproject.stdout.strip():
        return os.path.realpath(superproject.stdout.strip())
    toplevel = git(FACTORY, "rev-parse", "--show-toplevel")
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


def missing(root, factory=FACTORY):
    paths = [rel for rel in scaffold_paths(factory) if not os.path.lexists(os.path.join(root, rel))]
    links = [f".claude/skills/{name}" for name in skill_names(factory)
             if not os.path.lexists(os.path.join(root, ".claude/skills", name))]
    return paths + links


def fail(lines, rel, reason):
    for _, line in sorted(lines):
        print(line)
    sys.stderr.write(f"init: cannot write {rel}: {reason}\n")
    sys.exit(1)


def main():
    root = project_root()
    if root is None:
        sys.stderr.write("init: not inside a git repository that installs the factory; nothing written\n")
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
        except OSError as error:
            fail(lines, rel, error)
        lines.append((rel, f"wrote {rel}"))
        written += 1

    links = os.path.join(root, ".claude/skills")
    for name in skill_names():
        rel = f".claude/skills/{name}"
        target = os.path.join(links, name)
        if os.path.lexists(target):
            lines.append((rel, f"kept  {rel}"))
            kept += 1
            continue
        link = through_link(root, rel)
        if link:
            fail(lines, rel, f"{link} is a link")
        destination = os.path.relpath(os.path.join(SKILLS, name), links)
        try:
            os.makedirs(links, exist_ok=True)
            os.symlink(destination, target)
        except OSError as error:
            fail(lines, rel, error)
        lines.append((rel, f"wrote {rel} -> {destination}"))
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
