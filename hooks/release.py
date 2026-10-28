#!/usr/bin/env python3
import json
import os
import sys

FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SETTINGS = ".claude/settings.json"
DOCUMENTS = "`flow.md`, `conventions.md`, `review.md`, `walks.md`, `constitution.md`"


def version():
    with open(os.path.join(FACTORY, ".claude-plugin/plugin.json"), encoding="utf-8") as handle:
        return "v" + json.load(handle)["version"]


def declared(project):
    try:
        with open(os.path.join(project, SETTINGS), encoding="utf-8") as handle:
            return json.load(handle)["extraKnownMarketplaces"]["factory"]["source"]["ref"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def note(project):
    running = version()
    if os.path.realpath(project) == FACTORY:
        return (f"The factory {running} runs this session from this working tree: its documents are `docs/` "
                f"({DOCUMENTS}), its skills are offered as /factory:<name>.")
    ref = declared(project)
    if ref == running:
        return (f"The factory {running} runs this session, the release {SETTINGS} declares: its documents are in "
                f"{os.path.join(FACTORY, 'docs')} ({DOCUMENTS}), its skills are offered as /factory:<name>.")
    wanted = f"declares {ref}" if ref else "declares no release of the factory"
    return (f"The factory {running} runs this session, but {SETTINGS} {wanted}: the skills and the guard are not "
            "this project's. Run `.factory/release install` and restart the session; until then, say so before "
            "any step.")


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    project = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": note(project)}},
              sys.stdout)


if __name__ == "__main__":
    main()
