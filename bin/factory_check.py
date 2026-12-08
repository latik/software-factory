#!/usr/bin/env python3
import fnmatch
import json
import os
import re
import subprocess
import sys

from init import (BLANK, CI, FACTORY, SETTINGS, SPEC_DIR, base_branch, base_ref, blanks, git, links_into_factory,
                  missing, own_checkout, own_ci, release, unlanded_numbers, unmerged)

CARRIED = "tools/factory"
INIT = f"python3 {os.path.join(FACTORY, 'bin/init.py')}"
WORDS = ".factory/words"
LAYERS = ".factory/layers"
OVERRIDES = ".factory/overrides"
LAYER_NAMES = ("factory", "stack", "product")
MOVE = f"python3 {os.path.join(FACTORY, 'bin/move.py')} moves it"
NAMES = ".factory/names.json"
HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


def declared_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [line.rstrip("\n") for line in handle if line.strip() and not line.lstrip().startswith("#")]


def tracked():
    output = subprocess.run(["git", "ls-files", "-z", "-s"], capture_output=True, check=True).stdout
    entries = {}
    for record in output.split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        entries[path.decode("utf-8", "surrogateescape")] = meta.split(b" ")[0].decode()
    return entries


def factory_files(factory=FACTORY):
    if own_checkout(factory):
        output = subprocess.run(["git", "-C", factory, "ls-files", "-z"], capture_output=True, check=True).stdout
        listed = [record.decode("utf-8", "surrogateescape") for record in output.split(b"\0") if record]
    else:
        listed = [os.path.relpath(os.path.join(directory, name), factory)
                  for directory, _, names in os.walk(factory) for name in names
                  if "__pycache__" not in directory.split(os.sep)]
    for rel in sorted(listed):
        path = os.path.join(factory, rel)
        if os.path.isfile(path) and not os.path.islink(path):
            yield rel, path


def words(findings):
    expressions = [(line, re.compile(line, re.IGNORECASE)) for line in declared_lines(WORDS) if not BLANK.search(line)]
    if not expressions:
        findings.append(f"{WORDS}: no expression, so the word check would pass on nothing")
    checked = 0
    for rel, path in factory_files():
        checked += 1
        with open(path, encoding="utf-8", errors="replace") as handle:
            for number, line in enumerate(handle, 1):
                for source, expression in expressions:
                    if expression.search(line):
                        findings.append(f"factory {rel}:{number}: names the product ({source})")
    return checked


def layers(files, findings):
    if not os.path.exists(LAYERS):
        return 0
    rules = []
    for line in declared_lines(LAYERS):
        if BLANK.search(line):
            continue
        layer, _, glob = line.partition(" ")
        if layer not in LAYER_NAMES or not glob.strip():
            findings.append(f"{LAYERS}: not a layer line: {line}")
            continue
        rules.append(glob.strip())
    for path in sorted(files):
        if not any(fnmatch.fnmatchcase(path, glob) for glob in rules):
            findings.append(f"{path}: in no layer")
    return len(files)


def copies(findings, notes):
    skills = os.path.join(FACTORY, "skills")
    factory_skills = set(os.listdir(skills)) if os.path.isdir(skills) else set()
    overrides = set(line.strip() for line in declared_lines(OVERRIDES))
    for root_dir in (".claude", ".agents"):
        local = os.path.join(root_dir, "skills")
        for name in sorted(os.listdir(local)) if os.path.isdir(local) else []:
            entry = os.path.join(local, name)
            if os.path.islink(entry) and not os.path.exists(entry):
                findings.append(f"{entry}: a link to nothing")
                continue
            if name not in factory_skills:
                continue
            if os.path.islink(entry) and links_into_factory(entry):
                findings.append(f"{entry}: links a carried factory skill; {MOVE}")
            elif name in overrides:
                notes.append(f"own skill: {name}, beside /factory:{name}")
            else:
                findings.append(f"{entry}: copies a factory skill")


def carried(files, findings):
    if CARRIED in files or any(path.startswith(CARRIED + "/") for path in files):
        findings.append(f"{CARRIED}: the factory is carried, not installed; {MOVE}")


def declared(findings):
    try:
        with open(SETTINGS, encoding="utf-8") as handle:
            ref = json.load(handle)["extraKnownMarketplaces"]["factory"]["source"]["ref"]
    except (OSError, ValueError, KeyError, TypeError):
        findings.append(f"{SETTINGS}: declares no release of the factory; {INIT} writes the declaration")
        return
    if ref != release():
        findings.append(f"{SETTINGS}: declares the factory {ref}, the gates run {release()}; "
                        ".factory/release install installs the declared one")


def scaffold(findings):
    for rel in missing("."):
        own = ", ".join(own_ci(".")) if rel == CI else ""
        findings.append(f"{rel}: missing; {INIT} writes it" + (f", or {own} runs .factory/check" if own else ""))
    for where, question in blanks("."):
        findings.append(f"{where}: blank: {question}")


def branch_point(notes):
    base = base_branch(".")
    ref = base_ref(".", base) if base else None
    fork = git(".", "merge-base", ref, "HEAD").stdout.strip() if ref else ""
    if base and not fork:
        notes.append(f"names and spec numbers: the base {base} is not in this clone; nothing judged")
    return base, ref, fork


def kinds(findings):
    if not os.path.exists(NAMES):
        return []
    try:
        with open(NAMES, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        findings.append(f"{NAMES}: cannot be read: {error}")
        return []
    listed = data.get("kinds") if isinstance(data, dict) else None
    if not isinstance(listed, list):
        findings.append(f"{NAMES}: holds no list of kinds")
        return []
    declared = []
    for kind in listed:
        if not isinstance(kind, dict) or not all(isinstance(kind.get(key), str) and kind[key]
                                                 for key in ("name", "files", "pattern")):
            findings.append(f"{NAMES}: a kind needs a name, files and a pattern: {json.dumps(kind)}")
            continue
        try:
            pattern = re.compile(kind["pattern"])
        except re.error as error:
            findings.append(f"{NAMES}: kind {kind['name']}: the pattern cannot be read: {error}")
            continue
        if "spec" not in pattern.groupindex:
            findings.append(f"{NAMES}: kind {kind['name']}: the pattern names no group spec")
            continue
        declared.append((kind["name"], kind["files"], pattern))
    return declared


def spec_numbers(base, ref, files, findings):
    held, unlanded = unlanded_numbers(".", ref, unmerged(".", ref))
    present = {match.group(0) for match in map(SPEC_DIR.match, files) if match}
    numbers = [int(SPEC_DIR.match(path).group(1)) for path in held | present] + [int(number) for number in unlanded]
    for path in sorted(present - held):
        number = SPEC_DIR.match(path).group(1)
        taken = sorted(other for other in held if SPEC_DIR.match(other).group(1) == number)
        if taken:
            free = str(max(numbers) + 1).zfill(len(number))
            findings.append(f"{path}: the base {base} holds {number} as {taken[0]}; the next free number is {free}")
    return len(present - held)


def untracked():
    listed = git(".", "ls-files", "-z", "--others", "--exclude-standard").stdout
    return [path for path in listed.split("\0") if path and os.path.isfile(path) and not os.path.islink(path)]


def names(fork, declared, findings):
    if not declared:
        return
    new = untracked()
    changed = git(".", "diff", "--name-only", "-z", fork).stdout.split("\0") + new
    specs = sorted({match.group(1) for match in map(SPEC_DIR.match, changed) if match})
    diff = git(".", "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff", "-U0", "--src-prefix=a/",
               "--dst-prefix=b/", fork).stdout
    for path in new:
        if any(fnmatch.fnmatchcase(path, glob) for _, glob, _ in declared):
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            diff += f"\ndiff --git a/{path} b/{path}\n+++ b/{path}\n@@ -0,0 +1 @@\n" + "".join(
                "+" + line + "\n" for line in lines)
    file, number, header = None, 0, False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            file, header = None, True
        elif header and line.startswith("+++ "):
            file = line[len("+++ b/"):] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            header = False
            found = HUNK.match(line)
            number = int(found.group(1)) if found else 0
        elif not header and line.startswith("+") and file:
            for name, glob, pattern in declared:
                if not fnmatch.fnmatchcase(file, glob):
                    continue
                for match in pattern.finditer(line[1:]):
                    if match.group("spec") not in specs:
                        findings.append(f"{file}:{number}: {name} {match.group(0)} carries spec {match.group('spec')}, "
                                        f"not one this branch changes ({', '.join(specs) or 'none'})")
            number += 1


def names_only():
    findings, notes = [], []
    base, ref, fork = branch_point(notes)
    declared = kinds(findings)
    added = 0
    if fork:
        added = spec_numbers(base, ref, [*tracked(), *untracked()], findings)
        names(fork, declared, findings)
    for note in notes:
        print(note)
    if findings:
        sys.stderr.write("\n".join(findings) + "\n")
        sys.exit(1)
    if fork:
        print(f"factory-check --names: base {base}, {added} spec director{'y' if added == 1 else 'ies'} added, "
              f"{len(declared) or 'no'} declared kind{'s' if len(declared) > 1 else ''}")


def main():
    if sys.argv[1:] == ["--names"]:
        names_only()
        return
    files = tracked()
    findings = []
    notes = []
    checked = words(findings)
    layered = layers(files, findings)
    copies(findings, notes)
    carried(files, findings)
    declared(findings)
    scaffold(findings)
    base, ref, fork = branch_point(notes)
    kinds_declared = kinds(findings)
    if fork:
        spec_numbers(base, ref, [*files, *untracked()], findings)
        names(fork, kinds_declared, findings)

    for note in notes:
        print(note)
    if findings:
        sys.stderr.write("\n".join(findings) + "\n")
        sys.exit(1)
    print(f"factory-check: {layered} tracked files each in a layer, {checked} factory files name nothing of the product")


if __name__ == "__main__":
    main()
