#!/usr/bin/env python3
import base64
import fcntl
import fnmatch
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time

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
BOARD = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "bin", "board.py")
OPERATORS = "();<>|&\n"
ASSIGNMENT = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.S)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][\w-]*)\1[^\n]*\n(.*?)^\s*\2[ \t]*$", re.S | re.M)
UNKNOWN = "${__command__}"
PLACEHOLDER = re.compile(r"\$\{__command_[0-9a-f]+_\d+__\}")
NONCE = os.urandom(8).hex()
DEPTH = 8
TOO_DEEP = "a command nested too deep to read"
PREFIXES = {"command", "builtin", "exec", "nohup", "time", "sudo", "doas", "env", "xargs", "timeout", "nice", "stdbuf",
            "ionice", "watch"}
SHELL_VALUES = {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}
CONTINUED = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")
APART = re.compile(r"(?<![|&])(\|&|\||&)(?![|&])")
LATEST = 1e11
KEYWORDS = {"{", "!", "if", "then", "else", "elif", "do", "while", "until"}
SHELLS = {"bash", "sh", "zsh", "dash"}
STALE = 86400
GLOBAL_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
VALUES = {
    "add": {"--chmod"},
    "commit": {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--reuse-message", "--reedit-message", "--fixup",
               "--squash", "--author", "--date", "--template", "--cleanup", "--trailer"},
    "restore": {"-s", "--source", "--conflict"},
    "checkout": {"-b", "-B", "--orphan", "--conflict"},
    "switch": {"-c", "-C", "--orphan", "--conflict"},
    "stash": {"-m", "--message"},
    "reset": set(),
    "clean": {"-e", "--exclude"},
}
WHOLE = {"switch", "rebase", "merge", "pull", "cherry-pick"}
STASH_READS = {"list", "show", "drop", "clear", "create", "store"}
STASH_WHOLE = {"pop", "apply", "branch", "save"}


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
    done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", root, "ls-files", "-z"], capture_output=True)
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
        return []
    try:
        with open(store, encoding="utf-8") as handle:
            snapshot = json.load(handle)
    except (OSError, ValueError):
        return []
    os.remove(store)
    admin = snapshot.get("registration")
    if not os.path.isdir(snapshot["root"]) or (admin and not os.path.isdir(admin)):
        return []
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
    return refusals


def git_out(root, *args):
    try:
        done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", root, *args], capture_output=True)
    except OSError:
        return None
    return done.stdout.decode("utf-8", "surrogateescape") if done.returncode == 0 else None


def worktree_root(directory):
    probe = os.path.realpath(directory)
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent


def common_dir(root):
    found = git_out(root, "rev-parse", "--git-common-dir")
    return os.path.realpath(os.path.join(root, found.strip())) if found and found.strip() else None


def worktrees(root):
    listed = git_out(root, "worktree", "list", "--porcelain") or ""
    trees = [os.path.realpath(line[len("worktree "):]) for line in listed.splitlines() if line.startswith("worktree ")]
    return [tree for tree in trees if os.path.isdir(tree)]


def home(payload):
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    root = worktree_root(project) if project else None
    common = common_dir(root) if root else None
    return (common, worktrees(root)) if common else (None, [])


def changed(root, untracked="all"):
    listed = git_out(root, "status", "--porcelain=v1", "-z", "--untracked-files=" + untracked)
    if listed is None:
        return []
    fields = listed.split("\0")
    paths = []
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:])
        if "R" in entry[:2] or "C" in entry[:2]:
            paths.append(fields[index])
            index += 1
    return paths


def staged(root):
    listed = git_out(root, "diff", "--cached", "--name-only", "-z")
    return set(filter(None, (listed or "").split("\0")))


def safe(name):
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


def edits_dir(common):
    return os.path.join(common, "factory", "edits")


def read_file(file):
    try:
        descriptor = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return {}
    try:
        with os.fdopen(descriptor, encoding="utf-8") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return {}
            data = json.load(handle)
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {root: {rel: when for rel, when in entries.items() if span(when)}
            for root, entries in data.items() if isinstance(entries, dict)}


def moment(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < LATEST


def span(value):
    if isinstance(value, list):
        return (value[0], value[1]) if len(value) == 2 and all(map(moment, value)) and value[1] <= value[0] else None
    return (value, value) if moment(value) else None


def read_records(common):
    directory = edits_dir(common)
    if os.path.realpath(directory) != directory:
        return {}
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return {}
    return {name[:-len(".json")]: read_file(os.path.join(directory, name)) for name in names if name.endswith(".json")}


def writers(records, root, live):
    found = {}
    for session, data in records.items():
        for rel, value in (data.get(root) or {}).items():
            if rel in live:
                found.setdefault(rel, []).append((*span(value), not isinstance(value, list), session))
    return {rel: sorted(entries, reverse=True) for rel, entries in found.items()}


def beats(first, second):
    when, since, tool, _ = first
    other_when, other_since, other_tool, _ = second
    return since > other_when or (tool and not other_tool and when >= other_since)


def holders(entries):
    return [entry for entry in entries if not any(beats(other, entry) for other in entries if other is not entry)]


def made(common, *parts):
    directory = common
    for part in parts:
        directory = os.path.join(directory, part)
        try:
            os.mkdir(directory)
        except FileExistsError:
            pass
        if os.path.islink(directory) or not os.path.isdir(directory):
            raise OSError("a link stands where " + directory + " should be")
    return directory


def write_json(file, data):
    if os.path.realpath(os.path.dirname(file)) != os.path.dirname(file):
        raise OSError("a link stands where " + os.path.dirname(file) + " should be")
    handle = tempfile.NamedTemporaryFile("w", dir=os.path.dirname(file), suffix=".tmp", delete=False,
                                         encoding="utf-8")
    with handle:
        json.dump(data, handle)
    os.replace(handle.name, file)


def record(common, session, writes, live, trees, since, started=None):
    directory = made(common, "factory", "edits")
    file = os.path.join(directory, safe(session) + ".json")
    lock = os.open(file[:-len(".json")] + ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        update(file, writes, live, trees, since, started)
    finally:
        os.close(lock)


def update(file, writes, live, trees, since, started):
    data = read_file(file)
    now = time.time()
    value = now if started is None else [now, min(started, now)]
    for root, rels in writes.items():
        data.setdefault(root, {}).update({rel: value for rel in rels})
    kept = {}
    for root, entries in data.items():
        if root not in trees:
            continue
        current = live[root] if root in live else set(changed(root))
        entries = {rel: when for rel, when in entries.items() if rel in current or span(when)[0] >= since}
        if entries:
            kept[root] = entries
    if kept or os.path.exists(file):
        write_json(file, kept)


def recorded_write(payload, path):
    session = payload.get("session_id")
    common, trees = home(payload) if session else (None, [])
    root = worktree_root(os.path.dirname(path)) if common else None
    if root not in trees:
        sys.exit(0)
    rel = os.path.relpath(os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)), root)
    rel = rel.replace(os.sep, "/")
    if rel.startswith("../"):
        sys.exit(0)
    since = time.time()
    live = {root: set(changed(root))}
    try:
        record(common, session, {root: [rel] if rel in live[root] else []}, live, trees, since)
    except OSError:
        pass
    sys.exit(0)


def marks(root):
    found = {}
    for rel in changed(root):
        try:
            status = os.lstat(os.path.join(root, rel))
            found[rel] = [status.st_size, status.st_mtime_ns]
        except OSError:
            found[rel] = None
    return found


def command_store(common, payload):
    key = payload.get("tool_use_id") or payload.get("session_id") or "bash"
    return os.path.join(common, "factory", "commands", safe(key) + ".json")


def drop_stale(directory):
    for name in os.listdir(directory):
        try:
            status = os.lstat(os.path.join(directory, name))
            if stat.S_ISREG(status.st_mode) and status.st_mtime < time.time() - STALE:
                os.remove(os.path.join(directory, name))
        except OSError:
            pass


def plain(word):
    try:
        word.encode()
    except UnicodeError:
        return False
    return bool(word) and "\0" not in word


def braced(word, limit=64):
    found = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not found:
        return [word]
    head, tail = word[:found.start()], word[found.end():]
    return [whole for part in found.group(1).split(",") for whole in braced(head + part + tail, limit)][:limit]


def deepest(path, roots):
    while path not in roots:
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent
    return path


def reached(payload, trees):
    cwd = os.path.realpath(payload.get("cwd") or os.getcwd())
    text = (payload.get("tool_input") or {}).get("command") or ""
    words = [os.path.expanduser(word) if word == "~" or word.startswith("~/") else word
             for word in re.split(r"[\s'\"`;|&()<>=]+", text) if plain(word)]
    bases, current, target = {cwd}, cwd, False
    for word in words:
        if target and not word.startswith("-"):
            current = os.path.normpath(os.path.join(current, word))
            bases.add(current)
            target = False
        else:
            target = word in ("cd", "pushd") or (target and word.startswith("-"))
    paths, climbing, leading = set(bases), set(), {}
    for word in {whole for word in words if "/" in word for whole in braced(word)}:
        if os.path.isabs(word):
            paths.add(os.path.normpath(word))
            continue
        word = os.path.normpath(word)
        if word.split(os.sep)[0] == ".." or re.search(r"[*?[]", word.split(os.sep)[0]):
            climbing.add(word)
        else:
            leading.setdefault(word.split(os.sep)[0], set()).add(word)
    for base in bases:
        below = {os.path.relpath(tree, base).split(os.sep)[0] for tree in trees if tree.startswith(base + os.sep)}
        for word in climbing.union(*(leading.get(name, ()) for name in below)):
            paths.add(os.path.normpath(os.path.join(base, word)))
    roots = set(trees)
    found = {worktree_root(cwd)} | {deepest(path, roots) for path in paths if not re.search(r"[*?[]", path)}
    for pattern in (path for path in paths if re.search(r"[*?[]", path)):
        parts = pattern.split(os.sep)
        found |= {tree for tree in trees if fnmatch.fnmatchcase(tree, os.sep.join(parts[:tree.count(os.sep) + 1]))}
    return [tree for tree in trees if tree in found]


def remember(payload):
    common, trees = home(payload) if payload.get("session_id") else (None, [])
    if not common:
        return
    store = command_store(common, payload)
    try:
        drop_stale(made(common, "factory", "commands"))
        write_json(store, {"started": time.time(), "trees": {tree: marks(tree) for tree in reached(payload, trees)}})
    except OSError:
        pass


def credit(payload):
    session = payload.get("session_id")
    common, trees = home(payload) if session else (None, [])
    if not common:
        return
    store = command_store(common, payload)
    try:
        if os.path.realpath(os.path.dirname(store)) != os.path.dirname(store):
            return
        with open(store, encoding="utf-8") as handle:
            state = json.load(handle)
        os.remove(store)
    except (OSError, ValueError, RecursionError):
        return
    started = state.get("started") if isinstance(state, dict) and moment(state.get("started")) else 0
    state = state if isinstance(state, dict) else {}
    tools = {}
    for data in read_records(common).values():
        for tree, entries in data.items():
            for rel, when in entries.items():
                if not isinstance(when, list):
                    tools[(tree, rel)] = max(when, tools.get((tree, rel), when))
    writes, live, since = {}, {}, time.time()
    trees_before = state.get("trees") if isinstance(state.get("trees"), dict) else {}
    for tree, before in trees_before.items():
        if tree not in trees or not isinstance(before, dict):
            continue
        after = marks(tree)
        live[tree] = set(after)
        writes[tree] = [rel for rel, mark in after.items()
                        if (rel not in before or before[rel] != mark) and tools.get((tree, rel), -1) < started]
    try:
        record(common, session, writes, live, trees, since, started)
    except OSError:
        pass


def simple_commands(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=OPERATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        tokens = re.findall(r"[^\s();<>|&]+|[();<>|&\n]+", text)
    commands, words, targets, skip, depth, apart = [], [], [], False, 0, False
    for token in tokens:
        if skip:
            skip = False
            targets.append(token)
            continue
        if token and all(letter in OPERATORS for letter in token):
            if set(token) <= set("<>&") and set(token) & set("<>"):
                if words and words[-1].isdigit():
                    words.pop()
                skip = True
                continue
            split = bool(APART.search(token))
            if words or targets:
                commands.append((words, apart or split or depth > 0, targets))
            depth = max(0, depth + token.count("(") - token.count(")"))
            words, targets, apart = [], [], split
            continue
        words.append(token)
    if words or targets:
        commands.append((words, apart or depth > 0, targets))
    return commands


def expand(word, variables):
    try:
        word.encode()
    except UnicodeError:
        return None
    if "\0" in word:
        return None
    word = os.path.expanduser(word)
    word = re.sub(r"\$\{(\w+)\}|\$(\w+)",
                  lambda match: variables.get(match.group(1) or match.group(2),
                                              os.environ.get(match.group(1) or match.group(2), match.group(0))),
                  word)
    return None if "$" in word or "`" in word else word


def moved(directory, target):
    if target is None or (directory is None and not os.path.isabs(target)):
        return None
    try:
        target.encode()
    except UnicodeError:
        return None
    return None if "\0" in target else os.path.normpath(os.path.join(directory or "", target))


def scan(text):
    hidden, comments, quote, escaped, at = [False] * len(text), [], None, False, 0
    levels, backtick = [], False
    while at < len(text):
        letter = text[at]
        if escaped:
            hidden[at], escaped = True, False
        elif quote == "'":
            hidden[at] = True
            quote = None if letter == "'" else quote
        elif quote == "$'":
            hidden[at] = True
            escaped = letter == "\\"
            quote = None if letter == "'" else quote
        elif letter == "\\":
            escaped = True
        elif text.startswith("$(", at):
            levels.append([quote, 0])
            quote = None
            at += 2
            continue
        elif letter == "`":
            backtick = not backtick
        elif letter == "'" and quote is None:
            hidden[at], quote = True, "$'" if at and text[at - 1] == "$" and not hidden[at - 1] else "'"
        elif letter == '"':
            quote = None if quote == '"' else '"'
        elif levels and quote is None and letter in "()":
            if letter == "(":
                levels[-1][1] += 1
            elif levels[-1][1]:
                levels[-1][1] -= 1
            else:
                quote = levels.pop()[0]
        elif letter == "#" and quote is None and (at == 0 or text[at - 1] in " \t\n;&|()"):
            ends = [found for found in (text.find("\n", at), text.find("`", at) if backtick else -1) if found >= 0]
            stop = min(ends) if ends else len(text)
            comments.append((at, stop))
            at = stop
            continue
        at += 1
    if quote in ("'", "$'"):
        hidden = [False] * len(text)
    return hidden, comments


def uncommented(text):
    _, comments = scan(text)
    pieces, last = [], 0
    for begin, stop in comments:
        pieces.append(text[last:begin])
        last = stop
    return "".join(pieces) + text[last:]


def substitutions(text, inner):
    hidden, _ = scan(text)
    pieces, last, at, depth, begin = [], 0, 0, 0, 0
    while at < len(text):
        if hidden[at]:
            at += 1
            continue
        if depth == 0 and text[at] == "`":
            stop = next((index for index in range(at + 1, len(text)) if text[index] == "`" and not hidden[index]), -1)
            if stop < 0:
                break
            key = "${__command_%s_%d__}" % (NONCE, len(inner))
            inner[key] = text[at + 1:stop]
            pieces += [text[last:at], key]
            last = at = stop + 1
            continue
        if text.startswith("$(", at):
            begin = at if depth == 0 else begin
            depth += 1
            at += 2
            continue
        if depth and text[at] == "(":
            depth += 1
        elif depth and text[at] == ")":
            depth -= 1
            if depth == 0:
                key = "${__command_%s_%d__}" % (NONCE, len(inner))
                inner[key] = text[begin + 2:at]
                pieces += [text[last:begin], key]
                last = at + 1
        at += 1
    pieces.append(text[last:])
    return "".join(pieces)


def shell_script(words):
    index = 1
    while index < len(words) and words[index] != "--":
        word = words[index]
        if word in SHELL_VALUES:
            index += 2
            continue
        if not word.startswith(("-", "+")):
            return None
        if word[1:2] != "-" and "c" in word[1:]:
            index += 2 if words[index + 1:index + 2] == ["--"] else 1
            return words[index] if index < len(words) else None
        index += 1
    return None


def git_verbs(text, cwd, depth=0, inner=None):
    if depth > DEPTH:
        yield TOO_DEEP, None, []
        return
    inner = {} if inner is None else inner
    text = HEREDOC.sub(lambda match: match.group(0)[:match.start(3) - match.start()], text)
    text = CONTINUED.sub(r"\1", uncommented(text))
    text = substitutions(text, inner)
    seen = set()

    def nested(words, directory):
        for word in words:
            for key in PLACEHOLDER.findall(word):
                if key in inner and key not in seen:
                    seen.add(key)
                    yield from git_verbs(inner[key], directory, depth + 1, inner)

    variables = {}
    directory = cwd
    for words, apart, targets in simple_commands(text):
        yield from nested(words + targets, directory)
        if words and words[0] == "export":
            words = words[1:]
        if words and all(ASSIGNMENT.match(word) for word in words):
            for word in words:
                name, value = ASSIGNMENT.match(word).groups()
                variables[name] = expand(value, variables) or UNKNOWN
            continue
        while words and (ASSIGNMENT.match(words[0]) or words[0] in PREFIXES | KEYWORDS):
            at = next((index for index, word in enumerate(words)
                       if os.path.basename(word) in SHELLS | {"git"} or word == "eval"), 0)
            words = words[at:] if words[0] in PREFIXES and at else words[1:]
        if not words:
            continue
        if os.path.basename(words[0]) in SHELLS:
            script = shell_script(words)
            if script is not None:
                yield from git_verbs(script, directory, depth + 1, inner)
            continue
        if words[0] == "eval":
            yield from git_verbs(" ".join(words[1:]), directory, depth + 1, inner)
            continue
        if words[0] in ("cd", "pushd", "popd"):
            target = words[1] if len(words) > 1 and words[0] != "popd" else "~" if words[0] == "cd" else "-"
            directory = None if target == "-" or target[:1] in "+-" else moved(directory, expand(target, variables))
            directory = directory if directory and not apart and os.path.isdir(directory) else None
            continue
        if os.path.basename(words[0]) != "git":
            continue
        here = directory
        index = 1
        while index < len(words) and words[index].startswith("-"):
            if words[index] == "-C" and index + 1 < len(words):
                here = moved(here, expand(words[index + 1], variables))
            index += 2 if words[index] in GLOBAL_VALUES else 1
        if index < len(words) and words[index] in VALUES.keys() | WHOLE:
            yield words[index], here, [expand(word, variables) or word for word in words[index + 1:]]
    yield from nested(PLACEHOLDER.findall(text), directory)


def split_arguments(verb, words):
    values = VALUES.get(verb, set())
    flags, positional, rest = set(), [], None
    index = 0
    while index < len(words):
        word = words[index]
        if rest is not None:
            rest.append(word)
        elif word == "--":
            rest = []
        elif word.startswith("--"):
            name = word.split("=", 1)[0]
            flags.add(name)
            if "=" not in word and name in values:
                index += 1
        elif word.startswith("-") and len(word) > 1:
            for at, letter in enumerate(word[1:], 1):
                flags.add("-" + letter)
                if "-" + letter in values:
                    index += 1 if at == len(word) - 1 else 0
                    break
        else:
            positional.append(word)
        index += 1
    return flags, positional, rest


def reach(verb, words, exists):
    flags, positional, rest = split_arguments(verb, words)
    paths = positional + (rest or [])
    if verb in WHOLE or "--pathspec-from-file" in flags:
        return None, False
    if verb == "commit":
        if flags & {"-a", "--all"}:
            return None, False
        return paths, True
    if verb in ("checkout", "reset"):
        if verb == "reset" and "--soft" in flags:
            return [], False
        if rest is not None:
            return rest, False
        if positional and exists(positional[0]):
            return positional, False
        return positional[1:] or None, False
    if verb == "stash":
        command = positional[0] if positional else None
        if command in STASH_READS:
            return [], False
        if command in STASH_WHOLE:
            return None, False
        return (positional[1:] if command == "push" else []) + (rest or []) or None, False
    if verb == "clean" and flags & {"-n", "--dry-run"}:
        return [], False
    return paths or None, False


def pathspec(spec, rel, prefix, root):
    if spec.startswith(":/"):
        spec, prefix = spec[2:], ""
    elif spec.startswith(":"):
        return True
    try:
        spec.encode()
    except UnicodeError:
        return True
    if "\0" in spec:
        return True
    if os.path.isabs(spec):
        full = os.path.relpath(os.path.join(os.path.realpath(os.path.dirname(spec)), os.path.basename(spec)), root)
    else:
        full = os.path.normpath(os.path.join(prefix, spec))
    full = full.replace(os.sep, "/")
    if full in (".", ""):
        return True
    if full.startswith("../"):
        return False
    if any(letter in spec for letter in "*?["):
        return fnmatch.fnmatchcase(rel, full) or fnmatch.fnmatchcase(rel, full + "/*")
    return rel == full or rel.startswith(full + "/")


def age(seconds):
    seconds = max(0, int(seconds))
    for unit, size in (("d", 86400), ("h", 3600), ("min", 60)):
        if seconds >= size:
            return f"{seconds // size} {unit} ago"
    return f"{seconds} s ago"


def held(root, session, records, cache):
    if root not in cache:
        found = {}
        if any(root in data for data in records.values()):
            for rel, entries in writers(records, root, set(changed(root))).items():
                holding = holders(entries)
                if all(holder != safe(session) for *_, holder in holding):
                    found[rel] = (holding[0][0], sorted(holder for *_, holder in holding))
        cache[root] = found
    return cache[root]


def refuse_verbs(payload):
    session = payload.get("session_id") or ""
    cwd = os.path.realpath(payload.get("cwd") or os.getcwd())
    text = (payload.get("tool_input") or {}).get("command") or ""
    verbs = list(git_verbs(text, cwd))
    common, trees = home(payload) if verbs else (None, [])
    every = read_records(common) if common else {}
    if not any(every.values()):
        return None
    cache, blocked, first = {}, {}, None
    for verb, here, words in verbs:
        target = worktree_root(here) if here else None
        for tree in [target] if target in trees else ([] if here else trees):
            records = held(tree, session, every, cache)
            if not records:
                continue
            prefix = os.path.relpath(os.path.realpath(here), tree) if here else ""
            paths, index = reach(verb, words, lambda word: bool(here) and os.path.lexists(os.path.join(here, word)))
            if paths and (not here or any("$" in spec or "`" in spec for spec in paths)):
                paths = None
            ready = staged(tree) if index else set()
            for rel, entry in records.items():
                if paths is None or rel in ready or any(pathspec(spec, rel, prefix, tree) for spec in paths):
                    blocked.setdefault(tree, {})[rel] = entry
                    first = first or verb
    if not blocked:
        return None
    count = sum(len(entries) for entries in blocked.values())
    label = first if first == TOO_DEEP else "git " + first
    lines = [f"BLOCKED {label}: it reaches {count} file{'s' if count > 1 else ''} another session wrote and "
             "has not committed"]
    now = time.time()
    for tree, entries in sorted(blocked.items()):
        if tree != worktree_root(cwd):
            lines.append(f"in {tree}:")
        for rel, (when, holding) in sorted(entries.items()):
            lines.append(f"{rel} — session{'s' if len(holding) > 1 else ''} {', '.join(holding)}, {age(now - when)}")
    lines.append(f"The session that wrote them commits or restores them, or the owner does. python3 {BOARD} "
                 "prints the board.")
    return "\n".join(lines)


def bash(payload):
    store = snapshot_of(payload)
    if payload.get("hook_event_name") == "PostToolUse":
        refusals = restore(store)
        credit(payload)
        if refusals:
            fail("\n".join(refusals))
        sys.exit(0)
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
    refusal = refuse_verbs(payload)
    if refusal:
        if os.path.exists(store):
            os.remove(store)
        fail(refusal)
    remember(payload)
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
    if payload.get("hook_event_name") == "PostToolUse":
        recorded_write(payload, path)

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
