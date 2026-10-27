#!/usr/bin/env python3
import fnmatch
import os
import re
import subprocess
import sys

from init import BLANK, blanks, missing

PLACE = "tools/factory"
WORDS = ".factory/words"
LAYERS = ".factory/layers"
OVERRIDES = ".factory/overrides"
LAYER_NAMES = ("factory", "stack", "product")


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


def factory_files():
    output = subprocess.run(["git", "ls-files", "-z", "--recurse-submodules", "--", PLACE],
                            capture_output=True, check=True).stdout
    for path in sorted(record.decode("utf-8", "surrogateescape") for record in output.split(b"\0") if record):
        if os.path.isfile(path) and not os.path.islink(path):
            yield path


def words(findings):
    expressions = [(line, re.compile(line, re.IGNORECASE)) for line in declared_lines(WORDS) if not BLANK.search(line)]
    if not expressions:
        findings.append(f"{WORDS}: no expression, so the word check would pass on nothing")
    checked = 0
    for path in factory_files():
        checked += 1
        with open(path, encoding="utf-8", errors="replace") as handle:
            for number, line in enumerate(handle, 1):
                for source, expression in expressions:
                    if expression.search(line):
                        findings.append(f"{path}:{number}: names the product ({source})")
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
    skills = os.path.join(PLACE, "skills")
    factory_skills = set(os.listdir(skills)) if os.path.isdir(skills) else set()
    overrides = set(line.strip() for line in declared_lines(OVERRIDES))
    local = os.path.join(".claude", "skills")
    for name in sorted(os.listdir(local)) if os.path.isdir(local) else []:
        entry = os.path.join(local, name)
        if os.path.islink(entry) and not os.path.exists(entry):
            findings.append(f"{entry}: a link to nothing")
            continue
        if name not in factory_skills:
            continue
        if os.path.islink(entry) and os.path.realpath(entry) == os.path.realpath(os.path.join(skills, name)):
            continue
        if name in overrides:
            notes.append(f"override: {name}")
        else:
            findings.append(f"{entry}: copies a factory skill")


def pin(files, findings):
    if not os.path.exists(".gitmodules"):
        return
    with open(".gitmodules", encoding="utf-8") as handle:
        declared = re.search(r"^\s*path\s*=\s*" + re.escape(PLACE) + r"\s*$", handle.read(), re.MULTILINE)
    if declared and files.get(PLACE) != "160000":
        findings.append(f"{PLACE}: tracked files, not a pinned factory")


def scaffold(findings):
    if not os.path.isdir(os.path.join(PLACE, "scaffold")):
        return
    for rel in missing(".", PLACE):
        findings.append(f"{rel}: missing; python3 {PLACE}/bin/init.py writes it")
    for where, question in blanks(".", PLACE):
        findings.append(f"{where}: blank: {question}")


def main():
    files = tracked()
    findings = []
    notes = []
    checked = words(findings)
    layered = layers(files, findings)
    copies(findings, notes)
    pin(files, findings)
    scaffold(findings)

    for note in notes:
        print(note)
    if findings:
        sys.stderr.write("\n".join(findings) + "\n")
        sys.exit(1)
    print(f"factory-check: {layered} tracked files each in a layer, {checked} factory files name nothing of the product")


if __name__ == "__main__":
    main()
