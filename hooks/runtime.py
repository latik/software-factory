import json
import os
import sys

ANTIGRAVITY_KEYS = (
    "hookEventName",
    "toolCall",
    "conversationId",
    "workspacePaths",
    "transcriptPath",
    "artifactDirectoryPath",
)


def str_field(mapping, key):
    value = mapping.get(key) if isinstance(mapping, dict) else None
    return value if isinstance(value, str) else ""


def is_antigravity(payload):
    return isinstance(payload, dict) and (
        bool(payload.get("_antigravity")) or any(key in payload for key in ANTIGRAVITY_KEYS)
    )


def project_dir(payload, antigravity=None):
    ag = is_antigravity(payload) if antigravity is None else antigravity
    if not ag and os.environ.get("CLAUDE_PROJECT_DIR"):
        return os.environ["CLAUDE_PROJECT_DIR"]
    workspaces = payload.get("workspacePaths") if isinstance(payload, dict) else None
    if isinstance(workspaces, list):
        for entry in workspaces:
            if isinstance(entry, str) and entry:
                return entry
    if ag:
        return str_field(payload, "cwd")
    return ""


def workspace_dir(payload):
    return project_dir(payload) or str_field(payload, "cwd")


def effective_cwd(payload):
    return str_field(payload, "cwd") or workspace_dir(payload) or os.getcwd()


def session_id(payload):
    return str_field(payload, "session_id") or str_field(payload, "conversationId")


def _edit_pairs(items, old_key, new_key):
    return [
        {"old_string": str_field(item, old_key), "new_string": str_field(item, new_key)}
        for item in (items if isinstance(items, list) else [])
        if isinstance(item, dict)
    ]


def normalize_tool_event(payload):
    if not is_antigravity(payload):
        return payload
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    name = tool_call.get("name") or ""
    args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}
    tool_name, tool_input = name, args
    if name == "run_command":
        tool_name = "Bash"
        tool_input = {"command": str_field(args, "CommandLine")}
    elif name == "write_file":
        path = str_field(args, "Path")
        content = str_field(args, "Content")
        if args.get("Append"):
            tool_name = "Edit"
            tool_input = {"file_path": path, "old_string": "", "new_string": content}
        else:
            tool_name = "Write"
            tool_input = {"file_path": path, "content": content}
    elif name == "write_to_file":
        tool_name = "Write"
        tool_input = {"file_path": str_field(args, "TargetFile"), "content": str_field(args, "CodeContent")}
    elif name == "edit_file":
        path = str_field(args, "Path")
        edits = args.get("Edits")
        if isinstance(edits, list):
            tool_name = "MultiEdit"
            tool_input = {"file_path": path, "edits": _edit_pairs(edits, "Target", "Replacement")}
        else:
            tool_name = "Edit"
            tool_input = {
                "file_path": path,
                "old_string": str_field(args, "Target"),
                "new_string": str_field(args, "Replacement"),
            }
    elif name == "replace_file_content":
        tool_name = "Edit"
        tool_input = {
            "file_path": str_field(args, "TargetFile"),
            "old_string": str_field(args, "TargetContent"),
            "new_string": str_field(args, "ReplacementContent"),
        }
    elif name == "multi_replace_file_content":
        tool_name = "MultiEdit"
        tool_input = {
            "file_path": str_field(args, "TargetFile"),
            "edits": _edit_pairs(args.get("ReplacementChunks"), "TargetContent", "ReplacementContent"),
        }
    return {
        "_antigravity": True,
        "hook_event_name": str_field(payload, "hookEventName") or str_field(payload, "hook_event_name"),
        "session_id": session_id(payload),
        "tool_use_id": str_field(tool_call, "id") or str_field(payload, "tool_use_id"),
        "cwd": str_field(payload, "cwd"),
        "workspacePaths": payload.get("workspacePaths"),
        "tool_name": tool_name,
        "tool_input": tool_input,
    }


def emit_session_start(context, antigravity, stream=None):
    out = sys.stdout if stream is None else stream
    if antigravity:
        json.dump({"injectSteps": [{"systemMessage": {"systemMessage": context}}]}, out)
    else:
        json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}, out)


def allow_tool(payload=None, stream=None):
    if is_antigravity(payload):
        out = sys.stdout if stream is None else stream
        if payload.get("hook_event_name") == "PostToolUse":
            json.dump({}, out)
        else:
            json.dump({"decision": "allow"}, out)
    sys.exit(0)


def deny_tool(message, payload=None, stdout=None, stderr=None):
    if is_antigravity(payload):
        out = sys.stdout if stdout is None else stdout
        if payload.get("hook_event_name") == "PostToolUse":
            json.dump({"overwriteResult": message}, out)
        else:
            json.dump({"decision": "deny", "reason": message}, out)
        sys.exit(0)
    err = sys.stderr if stderr is None else stderr
    err.write(message + "\n")
    sys.exit(2)
