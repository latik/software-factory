#!/usr/bin/env python3
import re
import subprocess
import sys

VERSION = re.compile(r"\*\*Version(?::\*\*|\*\*:)\s*(\d+(?:\.\d+)*)")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True)


def version_at(commit, path):
    shown = git("show", f"{commit}:{path}")
    if shown.returncode != 0:
        return None, False
    found = VERSION.search(shown.stdout.decode("utf-8", "replace"))
    return (tuple(int(part) for part in found.group(1).split(".")) if found else None), True


def spelled(version):
    return ".".join(map(str, version)) if version else "none"


def amendments(path, findings):
    listed = git("log", "--format=%H", "--reverse", "--", path).stdout.decode().split()
    for commit in listed:
        short = commit[:7]
        after, present = version_at(commit, path)
        before, existed = version_at(commit + "^", path)
        if not present:
            findings.append(f"{short} {path}: removed")
        elif after is None:
            findings.append(f"{short} {path}: carries no **Version:** line")
        elif existed and (before is None or after <= before):
            findings.append(f"{short} {path}: changed without a higher version ({spelled(before)} -> {spelled(after)})")
    return len(listed)


def main():
    paths = sys.argv[1:]
    if not paths:
        sys.stderr.write("usage: constitution_check.py <constitution>...\n")
        sys.exit(2)
    if git("rev-parse", "--is-shallow-repository").stdout.strip() == b"true":
        sys.stderr.write("constitution-check: a shallow clone hides the amendments; fetch the whole history\n")
        sys.exit(1)
    findings = []
    counted = sum(amendments(path, findings) for path in paths)
    if findings:
        sys.stderr.write("\n".join(findings) + "\n")
        sys.exit(1)
    print(f"constitution-check: {counted} commits change {', '.join(paths)}, each under a higher version")


if __name__ == "__main__":
    main()
