#!/usr/bin/env python3
"""PreToolUse hook on the Agent tool: show which agent starts and on what, in a Pavedline project. Never blocks and
never changes the call. (SubagentStart and SubagentStop messages are not drawn by the terminal: seen live on Claude
Code 2.1.358. When an agent finishes, Claude Code prints its description, which carries the name: finish-rules.md.)"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

PREFIX = "pavedline:"


def main():
    event = _common.read_event() or {}
    ti = event.get("tool_input")
    if not isinstance(ti, dict) or not os.path.isfile(os.path.join(_common.project_dir(event), "STATE.md")):
        sys.exit(0)
    kind, task = ti.get("subagent_type"), ti.get("description")
    name = _common.clean(kind, 80) if isinstance(kind, str) else ""
    name = (name[len(PREFIX):] if name.startswith(PREFIX) else name) or "general-purpose"
    task = _common.clean(task, 120) if isinstance(task, str) else ""
    if task.lower().startswith(name.lower() + ":"):
        task = task[len(name) + 1:].strip()
    print(json.dumps({"systemMessage": "Pavedline agent · %s%s" % (name, " · " + task if task else "")}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
