#!/usr/bin/env python3
import json
import os
import re
import shutil
import sys

from init import (BLANK, CI, FACTORY, RELEASE, SCAFFOLD, SETTINGS, git, release, links_into_factory, own_ci, runs_gates,
                  scaffold_paths, through_link)

CARRIED = "tools/factory"
CONSTITUTION = ".specify/memory/constitution.md"
NAMES = sorted((name for name in os.listdir(os.path.join(FACTORY, "skills"))
                if os.path.isdir(os.path.join(FACTORY, "skills", name))), key=len, reverse=True)
BARE = re.compile(r"(?<![\w:/.\-])/(" + "|".join(map(re.escape, NAMES)) + r"|speckit\.[a-z]+)(?![\w\-])")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def prefixed(text):
    def name(match):
        found = match.group(1)
        step = "speckit-" + found[len("speckit."):] if found.startswith("speckit.") else found
        return "/factory:" + step if step in NAMES else match.group(0)
    return BARE.sub(name, text)


def changed_region(old, new):
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    start = 0
    while start < min(len(old_lines), len(new_lines)) and old_lines[start] == new_lines[start]:
        start += 1
    end = 0
    while (end < min(len(old_lines), len(new_lines)) - start
           and old_lines[len(old_lines) - 1 - end] == new_lines[len(new_lines) - 1 - end]):
        end += 1
    return "".join(old_lines[start:len(old_lines) - end]), "".join(new_lines[start:len(new_lines) - end])


def as_pattern(passage):
    parts = BLANK.split(passage)
    return re.compile("".join(re.escape(part) if index % 2 == 0 else r"(.+?)" for index, part in enumerate(parts)))


def carry_over(text, old, new):
    was, becomes = changed_region(old, new)
    if not was:
        return None
    found = as_pattern(was).search(text)
    if not found:
        return None
    answers = iter(found.groups())
    filled = BLANK.sub(lambda blank: next(answers, blank.group(0)), becomes)
    return text[:found.start()] + filled + text[found.end():]


def declare(text):
    settings = json.loads(text)
    hooks = settings.get("hooks") or {}
    for event in list(hooks):
        kept = []
        for entry in hooks[event]:
            commands = [hook for hook in entry.get("hooks") or [] if CARRIED + "/" not in hook.get("command", "")]
            if commands:
                kept.append(dict(entry, hooks=commands))
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if "hooks" in settings and not hooks:
        del settings["hooks"]
    declared = json.loads(read(os.path.join(SCAFFOLD, SETTINGS)).replace(RELEASE, release()))
    settings.setdefault("extraKnownMarketplaces", {})["factory"] = declared["extraKnownMarketplaces"]["factory"]
    settings.setdefault("enabledPlugins", {})["factory@factory"] = True
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def drop_copy(root):
    links = os.path.join(root, ".claude/skills")
    for name in sorted(os.listdir(links)) if os.path.isdir(links) else []:
        entry = os.path.join(links, name)
        if os.path.islink(entry) and links_into_factory(entry):
            if git(root, "ls-files", "--error-unmatch", f".claude/skills/{name}").returncode == 0:
                git(root, "rm", "-q", "--cached", f".claude/skills/{name}")
            os.unlink(entry)
    if os.path.isdir(links) and not os.listdir(links):
        os.rmdir(links)
    found = git(root, "rev-parse", "--git-path", "modules/" + CARRIED).stdout.strip()
    module = os.path.join(root, found) if found else None
    linked = (os.path.realpath(os.path.join(root, git(root, "rev-parse", "--git-dir").stdout.strip()))
              != os.path.realpath(os.path.join(root, git(root, "rev-parse", "--git-common-dir").stdout.strip())))
    if not linked:
        git(root, "submodule", "deinit", "-q", "-f", CARRIED)
    removed = git(root, "rm", "-r", "-q", "-f", CARRIED)
    if removed.returncode != 0:
        sys.stderr.write(f"move: git rm {CARRIED} failed: {removed.stderr}")
        sys.exit(1)
    if module:
        shutil.rmtree(module, ignore_errors=True)
        try:
            os.removedirs(os.path.dirname(module))
        except OSError:
            pass
    shutil.rmtree(os.path.join(root, CARRIED), ignore_errors=True)
    if os.path.isdir(os.path.join(root, "tools")) and not os.listdir(os.path.join(root, "tools")):
        os.rmdir(os.path.join(root, "tools"))
    declared = os.path.join(root, ".gitmodules")
    if os.path.exists(declared) and not read(declared).strip():
        git(root, "rm", "-q", "-f", ".gitmodules")
    return linked


def main():
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_PROJECT_DIR"):
        sys.stderr.write("move: run it in a terminal, not through a session: the session's guard would put the "
                         f"protected {SETTINGS} back; nothing written\n")
        sys.exit(2)
    toplevel = git(os.getcwd(), "rev-parse", "--show-toplevel")
    root = os.path.realpath(toplevel.stdout.strip()) if toplevel.returncode == 0 else None
    old_scaffold = os.path.join(root or "", CARRIED, "scaffold")
    if root is None or root == FACTORY or not os.path.isdir(old_scaffold):
        sys.stderr.write(f"move: not inside a project that carries the factory as {CARRIED}; nothing written\n")
        sys.exit(2)

    for rel in [CARRIED, *scaffold_paths(), ".claude/skills"]:
        link = through_link(root, rel + "/")
        if link:
            sys.stderr.write(f"move: {link} is a link; the move writes and removes nothing through one; "
                             "nothing written\n")
            sys.exit(2)

    trial = git(root, "rm", "-r", "-n", "-q", "-f", CARRIED)
    if trial.returncode != 0:
        sys.stderr.write(f"move: git rm {CARRIED} would fail: {' '.join(trial.stderr.split())}; nothing written\n")
        sys.exit(2)

    old = {}
    for rel in scaffold_paths(os.path.join(root, CARRIED)):
        old[rel] = read(os.path.join(old_scaffold, rel))
    wrote, listed = [], []
    own = own_ci(root) if not os.path.lexists(os.path.join(root, CI)) else []
    for rel in scaffold_paths():
        target = os.path.join(root, rel)
        if rel == CI and own:
            continue
        new = read(os.path.join(SCAFFOLD, rel))
        if rel == SETTINGS and os.path.isfile(target):
            text = declare(read(target))
        elif not os.path.lexists(target):
            text = new.replace(RELEASE, release()) if rel == SETTINGS else new
        elif rel == CONSTITUTION:
            listed.append(rel)
            continue
        else:
            text = read(target)
            if rel in old and old[rel] != new:
                moved = carry_over(text, old[rel], new)
                if moved is None:
                    listed.append(rel)
                else:
                    text = moved
            text = prefixed(text)
        if not os.path.lexists(target) or text != read(target):
            write(target, text)
            shutil.copymode(os.path.join(SCAFFOLD, rel), target)
            wrote.append(rel)

    linked = drop_copy(root)
    named = git(root, "grep", "-l", "-I", "--untracked", CARRIED + "/", "--", ".", ":!specs").stdout.split()
    listed = sorted(set(listed) | set(named))

    for rel in sorted(wrote):
        print(f"wrote {rel}")
    print(f"removed {CARRIED} and the links to it")
    for rel in listed:
        print(f"owner {rel}: still the old way; change it by hand")
    if own and not any(runs_gates(root, rel) for rel in own):
        print(f"owner {', '.join(own)}: no CI definition runs .factory/check; make one run it")
    if linked:
        print(f"main checkout: once the move has landed there, git submodule deinit -f {CARRIED}, then remove "
              f".git/modules/{CARRIED} and {CARRIED}")
    print(f"move: the project declares the factory {release()}; .factory/release install installs it, "
          f"then .factory/check and a commit taking {release()}")


if __name__ == "__main__":
    main()
