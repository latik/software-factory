#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys

from init import BLANK, FACTORY

DECLARATIONS = ".factory/comments.json"
PHP_WHITESPACE = " \t\n\r\0\x0b"
NON_LATIN = re.compile("[Ѐ-ԯᲀ-᲏ᴫᵸ᷸ⷠ-ⷿ⹃Ꙁ-ꚟ︮︯"
                       "\U0001e030-\U0001e06d\U0001e08f]")
CITES = re.compile(r"\bD-(?:[a-z0-9]+-)*\d+\b|\bADR-\d{4}\b|\b(?:TODO|FIXME)\(#\d+\)|\(\d{3}(?:[),]|\s+(?:FR|NFR|US|SC)-\d+\b"
                   r"|\s+\S+\.md\b|\s+(?:research|plan|data-model|quickstart|contracts|review|spec)\b)", re.ASCII)
BARE_TODO = re.compile(r"\b(TODO|FIXME)\b(?!\(#\d+\))", re.ASCII)
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", re.ASCII)
OPENS_MID_BLOCK = re.compile(r"^\*(\s|/|$)", re.ASCII)
BLOCK_OPENER = re.compile(r"^/\*+")
TRIPLE = re.compile(r"\"\"\"|'''")
HEREDOC = re.compile(r"(?<![\w<])<<-?\\?(['\"]?)([A-Z_][A-Z0-9_]*)\1(?=[\s;|&)<>]|$)(?!>>[\s\"']|>>$)")


def trim(text, characters=PHP_WHITESPACE):
    return text.strip(characters)


def still_quoted(quoted, text):
    if quoted is not None and not TRIPLE.fullmatch(quoted):
        return None if text == quoted else quoted
    for token in TRIPLE.findall(text):
        if quoted is None:
            quoted = token
        elif token == quoted:
            quoted = None
    heredoc = HEREDOC.search(re.split(r"\s#", text, maxsplit=1)[0]) if quoted is None else None
    return heredoc.group(2) if heredoc else quoted


def load():
    if not os.path.exists(DECLARATIONS):
        return {}
    with open(DECLARATIONS, encoding="utf-8") as handle:
        return json.load(handle)


def base(declarations):
    since = declarations.get("since")
    if not since:
        return subprocess.run(["git", "hash-object", "-t", "tree", os.devnull], capture_output=True, text=True,
                              check=True).stdout.strip()
    blank = BLANK.search(str(since))
    if blank:
        sys.stderr.write(f"comments-check: {DECLARATIONS}: blank: {blank.group(1)}; "
                         f"python3 {os.path.join(FACTORY, 'bin/factory_check.py')} names every blank\n")
        sys.exit(1)
    found = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{since}^{{commit}}"],
                           capture_output=True, text=True)
    if found.returncode != 0:
        sys.stderr.write(f"comments-check: {DECLARATIONS} judges comments since {since}, which is no tag in this clone\n")
        sys.exit(1)
    return found.stdout.strip()


def extensions(listed):
    return re.compile(r"\.(" + "|".join(map(re.escape, listed)) + r")$") if listed else None


def declared(pattern, path):
    return pattern is not None and pattern.search(path) is not None


class Gate:
    def __init__(self, declarations):
        directives = declarations.get("directives") or []
        self.judged = extensions(declarations.get("judged"))
        self.hash = extensions(declarations.get("hash"))
        self.directive = re.compile("^(" + "|".join(map(re.escape, directives)) + ")") if directives else None
        self.conventions = declarations.get("conventions") or "the factory's conventions § Comments"
        self.violations = []
        self.comment = []
        self.read = 0

    def is_directive(self, body):
        return self.directive is not None and self.directive.match(body) is not None

    def prose(self, body):
        return body != "" and (not self.is_directive(body) or " -- " in body)

    def close(self, file):
        prose = sum(1 for entry in self.comment if entry["prose"])
        added = [entry for entry in self.comment if entry["added"]]
        tagged = any(entry["tag"] for entry in self.comment)
        text = " ".join(entry["text"] for entry in self.comment)
        if file is not None and prose > 1 and added:
            self.violations.append(f"{file}:{added[0]['line']}: prose in a comment runs past one line")
        if file is not None and prose == 1 and added and not tagged and not CITES.search(text):
            self.violations.append(
                f"{file}:{added[0]['line']}: a one-line comment names no source, as in (010 D-793), (042), "
                "(052 FR-11), (052 contracts/walk.md), (ADR-0039) or TODO(#41)")
        self.comment = []

    def judge_line(self, file, number, added, raw, text):
        if not added:
            return
        try:
            raw.decode("utf-8")
            valid = True
        except UnicodeDecodeError:
            valid = False
            self.violations.append(f"{file}:{number}: a comment is not valid UTF-8")
        if valid and NON_LATIN.search(text):
            self.violations.append(f"{file}:{number}: a comment is not in English")
        if BARE_TODO.search(text):
            self.violations.append(f"{file}:{number}: TODO or FIXME without a tracker reference, as in TODO(#123):")

    def line_comment(self, file, number, added, raw, text, marker):
        body = trim(text.lstrip(marker))
        self.comment.append({"line": number, "added": added,
                             "prose": not body.startswith("@") and self.prose(body), "tag": False, "text": body})
        self.judge_line(file, number, added, raw, text)

    def run(self, diff):
        file = None
        header = False
        in_block = False
        after_tag = False
        fresh = False
        hashed = False
        quoted = None
        line = 0

        for raw_row in diff.split(b"\n"):
            row = raw_row.decode("utf-8", "surrogateescape")
            if row.startswith("diff --git "):
                self.close(file)
                file = None
                header = True
                in_block = False
                quoted = None
                continue

            if header and row.startswith("+++ "):
                path = row[4:]
                hashed = declared(self.hash, path)
                judged = hashed or declared(self.judged, path)
                file = path[2:] if path.startswith("b/") and judged else None
                continue

            hunk = HUNK.match(row)
            if hunk:
                self.close(file)
                header = False
                in_block = False
                quoted = None
                fresh = True
                line = int(hunk.group(1))
                continue

            if header or file is None or row == "" or row[0] not in ("+", " "):
                continue

            added = row[0] == "+"
            raw = trim(raw_row[1:], PHP_WHITESPACE.encode())
            text = trim(row[1:])
            number = line
            line += 1

            if added and "\r" in text:
                self.violations.append(
                    f"{file}:{number}: an added line holds a carriage return, which hides what follows it")

            self.read += 1 if added else 0
            opens_mid_block = fresh and OPENS_MID_BLOCK.match(text) is not None
            fresh = False

            if hashed:
                if quoted is None and text.startswith("#") and not (number == 1 and text.startswith("#!")):
                    self.line_comment(file, number, added, raw, text, "#")
                else:
                    self.close(file)
                    quoted = still_quoted(quoted, text)
                continue

            if in_block or text.startswith("/*") or opens_mid_block:
                if not in_block:
                    self.close(file)
                    in_block = True
                    after_tag = False
                end = text.find("*/")
                inner = text if end == -1 else text[:end]
                body = trim(BLOCK_OPENER.sub("", inner, count=1).lstrip("*"))
                tag = body.startswith("@")
                after_tag = after_tag or tag
                self.comment.append({"line": number, "added": added, "prose": not after_tag and self.prose(body),
                                     "tag": tag, "text": body})
                self.judge_line(file, number, added, raw, text)
                if end != -1:
                    self.close(file)
                    in_block = False
                continue

            if text.startswith("//"):
                self.line_comment(file, number, added, raw, text, "/")
                continue

            self.close(file)

        self.close(file)


def main():
    if sys.argv[1:] == ["--base"]:
        print(base(load()))
        return
    source = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        if source is None:
            diff = sys.stdin.buffer.read()
        else:
            with open(source, "rb") as handle:
                diff = handle.read()
    except OSError:
        sys.stderr.write(f"comments-check: cannot read {source}\n")
        sys.exit(1)

    declarations = load()
    listed = (declarations.get("judged") or []) + (declarations.get("hash") or [])
    if not listed:
        sys.stderr.write(f"comments-check: no files declared to read; python3 {os.path.join(FACTORY, 'bin/init.py')} writes {DECLARATIONS}\n")
        sys.exit(1)
    for extension in listed:
        blank = BLANK.search(extension)
        if blank:
            sys.stderr.write(f"comments-check: {DECLARATIONS}: blank: {blank.group(1)}; "
                             f"python3 {os.path.join(FACTORY, 'bin/factory_check.py')} names every blank\n")
            sys.exit(1)
    gate = Gate(declarations)
    gate.run(diff)

    if gate.violations:
        sys.stderr.write("\n".join(gate.violations) + "\n")
        sys.stderr.write(f"comments-check: {gate.conventions} refuses these\n")
        sys.exit(1)

    print(f"comments-check: {gate.read} added lines read, none carries a comment the conventions refuse")


if __name__ == "__main__":
    main()
