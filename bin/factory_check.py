#!/usr/bin/env python3
import fnmatch
import json
import os
import re
import subprocess
import sys

from init import BLANK, CI, FACTORY, SETTINGS, blanks, links_into_factory, missing, own_checkout, own_ci, release

CARRIED = "tools/factory"
INIT = f"python3 {os.path.join(FACTORY, 'bin/init.py')}"
WORDS = ".factory/words"
LAYERS = ".factory/layers"
OVERRIDES = ".factory/overrides"
LAYER_NAMES = ("factory", "stack", "product")
MOVE = f"python3 {os.path.join(FACTORY, 'bin/move.py')} moves it"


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
    local = os.path.join(".claude", "skills")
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


def main():
    files = tracked()
    findings = []
    notes = []
    checked = words(findings)
    layered = layers(files, findings)
    copies(findings, notes)
    carried(files, findings)
    declared(findings)
    scaffold(findings)

    for note in notes:
        print(note)
    if findings:
        sys.stderr.write("\n".join(findings) + "\n")
        sys.exit(1)
    print(f"factory-check: {layered} tracked files each in a layer, {checked} factory files name nothing of the product")


if __name__ == "__main__":
    main()
