#!/usr/bin/env python3
import base64
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

DECLARATIONS = ".factory/guard.json"
SNAPSHOTS = os.path.join(tempfile.gettempdir(), "factory-guard-" + str(os.getuid()))
REGEX_META = re.compile(r"[\\^$|?+()\[\]{}]")

ENGLISH = ("English everywhere in code - identifiers, comments, logs (principle IX). Found: {found}\n"
           "User-facing text belongs in a translation catalog, not in source.")
ASSERTION = ("This edit removes an assertion from a test. A fix may not weaken the evidence that it worked: when "
             "a bug is fixed the failing test is written first and is not touched afterwards. If the assertion "
             "is genuinely wrong, say so and change it in a commit of its own.")
NON_LATIN = ("[Ѐ-ԯᲀ-᲏ᴫᵸ᷸ⷠ-ⷿ⹃Ꙁ-ꚟ︮︯"
             "\U0001e030-\U0001e06d\U0001e08f]")
ASSERT_WORDS = r"\b(assert\w*|expect|shouldReceive|willReturn)\b"
UNDONE = "The command changed it; the change was undone."
KEPT = "The command changed it outside the repository or past undoing; put it back by hand."
BLANK = re.compile(rb"\[\[blank:\s*(.*?)\]\]")


def fail(message):
    sys.stderr.write(message + "\n")
    sys.exit(2)


def whole_text(tool_input):
    return next((key for key in ("content", "new_source") if key in tool_input), None)


def added_text(tool_input):
    whole = whole_text(tool_input)
    if whole:
        return tool_input[whole] or ""
    parts = []
    if "new_string" in tool_input:
        parts.append(tool_input.get("new_string") or "")
    for edit in tool_input.get("edits") or []:
        parts.append(edit.get("new_string") or "")
    return "\n".join(parts)


def edit_pairs(tool_input):
    if "old_string" in tool_input:
        return [(tool_input.get("old_string") or "", tool_input.get("new_string") or "")]
    return [((e.get("old_string") or ""), (e.get("new_string") or ""))
            for e in (tool_input.get("edits") or [])]


def project_root(path, payload):
    probe = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    return os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ""


def load(root):
    file = os.path.join(root, DECLARATIONS)
    if not os.path.exists(file):
        return {}
    try:
        with open(file, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        fail("BLOCKED every edit\nguard.json: cannot read " + DECLARATIONS + ": " + str(error))


def compile_pattern(rule, key):
    return re.compile(rule[key], re.IGNORECASE if "i" in rule.get("flags", "") else 0)


def path_matches(spec, rel):
    if REGEX_META.search(spec):
        return re.search(spec, rel) is not None
    return fnmatch.fnmatchcase(rel, spec)


def term_change(pattern, tool_input, new):
    if whole_text(tool_input):
        return pattern.search(new)
    for old, fresh in edit_pairs(tool_input):
        terms = {m.group(0).lower() for m in pattern.finditer(old + "\n" + fresh)}
        for term in sorted(terms):
            word = re.compile(r"\b" + re.escape(term) + r"\b", re.IGNORECASE)
            if len(word.findall(old)) != len(word.findall(fresh)):
                return word.search(old) or word.search(fresh)
    return None


def found_text(rule, pattern, hit, new):
    if rule.get("found") == "line":
        return next((line.strip() for line in new.splitlines() if pattern.search(line)), "")[:120]
    return hit.group(0).strip()


DEFAULTS = [
    {"kind": "added", "code": True, "exempt": True, "pattern": NON_LATIN, "found": "line", "message": ENGLISH},
    {"kind": "removed", "tests": True, "pattern": ASSERT_WORDS, "flags": "i", "message": ASSERTION},
]
KINDS = {"protected", "term-change", "new-root-file", "added", "removed"}
PATTERN_KEYS = {"term-change": "terms", "added": "pattern", "removed": "pattern"}


def malformed(declarations):
    if not isinstance(declarations, dict):
        return "not an object"
    try:
        re.compile(declarations.get("exempt") or "")
        for rule in declarations.get("rules") or []:
            if not isinstance(rule, dict):
                return "a rule is not an object: " + json.dumps(rule)
            if rule.get("kind") not in KINDS:
                return "unknown kind " + str(rule.get("kind"))
            if rule["kind"] in PATTERN_KEYS:
                compile_pattern(rule, PATTERN_KEYS[rule["kind"]])
            if REGEX_META.search(rule.get("paths", "")):
                re.compile(rule["paths"])
    except (KeyError, TypeError, re.error) as error:
        return "a rule cannot be read: " + repr(error)
    return None


def same_file(first, second):
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def applies(rule, rel, path, root, code, tests, exempt):
    if rule.get("exempt") and exempt and re.search(exempt, rel):
        return False
    if rule.get("code"):
        return any(fnmatch.fnmatchcase(rel, spec) for spec in code)
    if rule.get("tests"):
        return "/tests/" in "/" + rel or rel.endswith(tuple(tests))
    if "paths" in rule:
        return path_matches(rule["paths"], rel)
    if "path" in rule:
        return rule["path"] == rel or same_file(os.path.join(root, rule["path"]), path)
    return True


def holds_blank(file):
    try:
        with open(file, "rb") as handle:
            return any(BLANK.search(line) for line in handle.read().splitlines())
    except OSError:
        return False


def check(rule, rel, path, tool_input, new):
    kind = rule.get("kind")
    message = rule.get("message", "")
    if kind == "protected":
        return None if holds_blank(path) else message
    if kind == "new-root-file":
        if "/" not in rel and os.path.splitext(rel)[1] and not os.path.exists(path):
            return message
        return None
    if kind == "term-change":
        hit = term_change(compile_pattern(rule, "terms"), tool_input, new)
        return message.replace("{found}", hit.group(0)) if hit else None
    if kind == "added":
        pattern = compile_pattern(rule, "pattern")
        hit = pattern.search(new)
        return message.replace("{found}", found_text(rule, pattern, hit, new)) if hit else None
    if kind == "removed":
        pattern = compile_pattern(rule, "pattern")
        pairs = edit_pairs(tool_input)
        if "content" in tool_input and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    pairs = [(handle.read(), tool_input["content"] or "")]
            except OSError as error:
                return "The file cannot be read to count what the write removes: " + str(error)
        before = sum(len(pattern.findall(old)) for old, _ in pairs)
        if sum(len(pattern.findall(fresh)) for _, fresh in pairs) < before:
            return message
    return None


def tracked(root):
    done = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True)
    return [name for name in done.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


def protected_files(root, rules):
    files = {}
    listed = None
    for rule in rules:
        if rule.get("kind") != "protected":
            continue
        if "path" in rule:
            files.setdefault(rule["path"], rule.get("message", ""))
        elif "paths" in rule:
            listed = tracked(root) if listed is None else listed
            for rel in listed:
                if path_matches(rule["paths"], rel):
                    files.setdefault(rel, rule.get("message", ""))
    return {rel: message for rel, message in files.items() if not holds_blank(os.path.join(root, rel))}


def encoded(file):
    try:
        with open(file, "rb") as handle:
            return base64.b64encode(handle.read()).decode()
    except FileNotFoundError:
        return None


def standing(file):
    try:
        status = os.lstat(file)
        return encoded(file) if stat.S_ISREG(status.st_mode) else False
    except FileNotFoundError:
        return None
    except OSError:
        return False


def put_back(root, file, before):
    if os.path.commonpath([root, os.path.realpath(os.path.dirname(file))]) != root:
        return False
    if os.path.isdir(file) and not os.path.islink(file):
        shutil.rmtree(file)
    elif os.path.lexists(file):
        os.remove(file)
    if before is not None:
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb") as handle:
            handle.write(base64.b64decode(before))
    return True


def snapshot_of(payload):
    key = payload.get("tool_use_id") or payload.get("session_id") or "bash"
    return os.path.join(SNAPSHOTS, re.sub(r"[^A-Za-z0-9_-]", "_", key) + ".json")


def private(directory):
    try:
        status = os.lstat(directory)
    except OSError:
        return False
    return stat.S_ISDIR(status.st_mode) and status.st_uid == os.getuid() and not status.st_mode & 0o077


def inside(rel):
    return not os.path.isabs(rel) and os.path.normpath(rel).split(os.sep)[0] != ".."


def registration(root):
    try:
        with open(os.path.join(root, ".git"), encoding="utf-8") as handle:
            pointer = handle.readline()
    except (OSError, UnicodeDecodeError):
        return None
    if not pointer.startswith("gitdir: "):
        return None
    admin = os.path.realpath(os.path.join(root, pointer[len("gitdir: "):].strip()))
    return admin if os.path.isdir(admin) else None


def restore(store):
    if not private(SNAPSHOTS):
        sys.exit(0)
    try:
        with open(store, encoding="utf-8") as handle:
            snapshot = json.load(handle)
    except (OSError, ValueError):
        sys.exit(0)
    os.remove(store)
    admin = snapshot.get("registration")
    if not os.path.isdir(snapshot["root"]) or (admin and not os.path.isdir(admin)):
        sys.exit(0)
    refusals = []
    for rel, (before, message) in sorted(snapshot["files"].items()):
        if not inside(rel):
            continue
        file = os.path.join(snapshot["root"], rel)
        if standing(file) == before:
            continue
        try:
            undone = put_back(os.path.realpath(snapshot["root"]), file, before)
        except OSError:
            undone = False
        refusals.append("BLOCKED " + rel + "\n" + message + "\n" + (UNDONE if undone else KEPT))
    if refusals:
        fail("\n".join(refusals))
    sys.exit(0)


def bash(payload):
    store = snapshot_of(payload)
    if payload.get("hook_event_name") == "PostToolUse":
        restore(store)
    root = project_root(os.path.join(payload.get("cwd") or os.getcwd(), "-"), payload)
    if not root:
        sys.exit(0)
    declarations = load(root)
    problem = malformed(declarations)
    if problem:
        fail("BLOCKED every edit\nguard.json: " + problem)
    files = protected_files(root, declarations.get("rules") or [])
    if files:
        try:
            os.makedirs(SNAPSHOTS, mode=0o700, exist_ok=True)
        except OSError:
            pass
        if not private(SNAPSHOTS):
            fail("BLOCKED every command\n" + SNAPSHOTS + " is not a directory only this user may read and write")
        with open(store, "w", encoding="utf-8") as handle:
            json.dump({"root": root, "registration": registration(root),
                       "files": {rel: [encoded(os.path.join(root, rel)), message] for rel, message in files.items()}},
                      handle)
    sys.exit(0)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)

    if payload.get("tool_name") == "Bash":
        bash(payload)
    tool_input = payload.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        sys.exit(0)
    if not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or os.getcwd(), path)

    root = project_root(path, payload)
    rel = os.path.relpath(path, root).replace(os.sep, "/") if root else path
    if rel.startswith("../"):
        sys.exit(0)

    declarations = load(root)
    problem = malformed(declarations)
    if problem:
        fail("BLOCKED every edit\nguard.json: " + problem)
    declared = declarations.get("rules") or []
    code = declarations.get("code") or []
    tests = declarations.get("tests") or []
    exempt = declarations.get("exempt")

    new = added_text(tool_input)
    for rule in declared + DEFAULTS:
        if not applies(rule, rel, path, root, code, tests, exempt):
            continue
        refusal = check(rule, rel, path, tool_input, new)
        if refusal is not None:
            fail("BLOCKED " + rel + "\n" + refusal)
    sys.exit(0)


if __name__ == "__main__":
    main()
