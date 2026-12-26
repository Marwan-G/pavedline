#!/usr/bin/env python3
"""PreToolUse guard: STATE.md stays small: 60 lines, 400 characters a line, 4,000 characters in all.

A write that makes an oversized file smaller is always allowed. The two character limits only warn in a project that
was not upgraded yet (no .pavedline.json), so an upgrade of the plugin never stops work in progress."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

CAP = _common.STATE_LINES


def _apply(text, old, new, replace_all):
    if not isinstance(old, str) or not isinstance(new, str) or old == "" or old not in text:
        return text
    return text.replace(old, new) if replace_all else text.replace(old, new, 1)


def main():
    event = _common.read_event()
    if event is None:
        sys.stderr.write("guard_state_size: no usable hook input; allowing.\n")
        _common.allow()
    ti = event.get("tool_input")
    if not isinstance(ti, dict) or not isinstance(ti.get("file_path"), str):
        _common.allow()
    if os.path.basename(ti["file_path"].replace("\\", "/")) != "STATE.md":
        _common.allow()
    tool = event.get("tool_name")
    current = _common.read_text(_common.resolve_path(event, ti["file_path"]))
    if tool == "Write":
        content = ti.get("content")
        if not isinstance(content, str):
            _common.allow()
        result = content
    elif tool == "Edit":
        result = _apply(current, ti.get("old_string"), ti.get("new_string"), ti.get("replace_all") is True)
    elif tool == "MultiEdit":
        edits = ti.get("edits")
        if not isinstance(edits, list):
            _common.allow()
        result = current
        for e in edits:
            if isinstance(e, dict):
                result = _apply(result, e.get("old_string"), e.get("new_string"), e.get("replace_all") is True)
    else:
        _common.allow()
    n = _common.count_lines(result)
    if n > CAP and n >= _common.count_lines(current):
        _common.block("STATE.md would be %d lines (cap %d). Move closed items to docs/archive/state-YYYY-MM.md first." % (n, CAP))
    problems = []
    longest = _common.longest_line(result)
    if longest > _common.STATE_LINE_CHARS and longest > _common.longest_line(current):
        problems.append("a line of %d characters (limit %d)" % (longest, _common.STATE_LINE_CHARS))
    if len(result) > _common.STATE_CHARS and len(result) > len(current):
        problems.append("%d characters in all (limit %d)" % (len(result), _common.STATE_CHARS))
    if problems:
        msg = ("STATE.md would have %s. Keep one short line per item (id and title) and put the detail in "
               "docs/CARRIED.md or docs/archive/." % " and ".join(problems))
        if not _common.project_version(_common.project_dir(event)):
            _common.warn("PreToolUse", msg + " This project is older than the limit: /pavedline:upgrade makes it fit.")
        _common.block(msg)
    _common.allow()


if __name__ == "__main__":
    main()
