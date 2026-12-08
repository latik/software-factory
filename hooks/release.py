#!/usr/bin/env python3
import json
import os
import signal
import subprocess
import sys

FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BOARD = os.path.join(FACTORY, "bin/board.py")
BOARD_LIMIT = 5
CONTEXT_LIMIT = 8000
CONTEXT_LINES = 200
SETTINGS = ".claude/settings.json"
DOCUMENTS = "`flow.md`, `conventions.md`, `review.md`, `walks.md`, `constitution.md`"
CLOSING = "Read it before a rebase, a landing or a commit in the main checkout."


def version():
    with open(os.path.join(FACTORY, ".claude-plugin/plugin.json"), encoding="utf-8") as handle:
        return "v" + json.load(handle)["version"]


def declared(project):
    try:
        with open(os.path.join(project, SETTINGS), encoding="utf-8") as handle:
            return json.load(handle)["extraKnownMarketplaces"]["factory"]["source"]["ref"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_antigravity(payload):
    return any(key in payload for key in ("hookEventName", "conversationId", "workspacePaths",
                                           "transcriptPath", "artifactDirectoryPath"))


def project_dir(payload, antigravity=False):
    if not antigravity and os.environ.get("CLAUDE_PROJECT_DIR"):
        return os.environ["CLAUDE_PROJECT_DIR"]
    workspaces = payload.get("workspacePaths")
    if isinstance(workspaces, list):
        for entry in workspaces:
            if isinstance(entry, str) and entry:
                return entry
    return payload.get("cwd") or os.getcwd()


def note(project, antigravity=False):
    running = version()
    skills = ("by name (for example, speckit-specify, full-review)"
              if antigravity else "as /factory:<name>")
    if os.path.realpath(project) == FACTORY:
        return (f"The factory {running} runs this session from this working tree: its documents are `docs/` "
                f"({DOCUMENTS}), its skills are offered {skills}.")
    ref = declared(project)
    if ref == running:
        return (f"The factory {running} runs this session, the release {SETTINGS} declares: its documents are in "
                f"{os.path.join(FACTORY, 'docs')} ({DOCUMENTS}), its skills are offered {skills}.")
    wanted = f"declares {ref}" if ref else "declares no release of the factory"
    return (f"The factory {running} runs this session, but {SETTINGS} {wanted}: the skills and the guard are not "
            "this project's. Run `.factory/release install` and restart the session; until then, say so before "
            "any step.")


def units(text):
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def fitted(lines, ask, room, rows):
    whole = "\n".join(lines + [f"{ask} prints it again. {CLOSING}"])
    if units(whole) <= room and len(lines) < rows:
        return whole
    kept, size = [], 0
    for line in lines:
        closing = f"The board is cut here, {len(lines) - len(kept) - 1} lines left out; {ask} prints it all. {CLOSING}"
        if size + units(line) + 1 + units(closing) > room or len(kept) + 2 > rows:
            break
        kept.append(line)
        size += units(line) + 1
    return "\n".join(kept + [f"The board is cut here, {len(lines) - len(kept)} lines left out; {ask} prints it all. "
                             f"{CLOSING}"])


def board(project, session, room, rows):
    ask = f"`python3 {BOARD}" + (f" --session {session}`" if session else "`")
    try:
        process = subprocess.Popen([sys.executable, BOARD] + (["--session", session] if session else []), cwd=project,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   text=True, start_new_session=True)
    except OSError:
        return None
    try:
        printed, _ = process.communicate(timeout=BOARD_LIMIT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return f"The session board did not finish within {BOARD_LIMIT} seconds; {ask} prints it."
    if process.returncode != 0 or not printed.strip():
        return None
    return fitted(printed.strip().split("\n"), ask, room, rows)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    antigravity = is_antigravity(payload)
    project = project_dir(payload, antigravity=antigravity)
    session = payload.get("session_id") or payload.get("conversationId")
    if not isinstance(session, str):
        session = None
    context = note(project, antigravity=antigravity)
    shown = board(project, session, CONTEXT_LIMIT - units(context) - 2,
                  CONTEXT_LINES - len(context.split("\n")) - 1)
    if shown:
        context += "\n\n" + shown
    if antigravity:
        json.dump({"injectSteps": [{"systemMessage": {"systemMessage": context}}]}, sys.stdout)
    else:
        json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}, sys.stdout)


if __name__ == "__main__":
    main()
