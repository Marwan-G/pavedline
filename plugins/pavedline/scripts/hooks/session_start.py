#!/usr/bin/env python3
"""SessionStart hook: give Claude the project state as plain facts, and show the person where they are and the
command that continues. It also notes where this session started, so the Stop hook can tell when a piece ended."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

MAX_CHARS = 4000
KEEP_DAYS = 14


def clip(text):
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS].rstrip() + "\n… (truncated)"


def first_paragraph(text):
    lines = text.replace("\r\n", "\n").split("\n")
    para, started = [], False
    for line in lines:
        if line.lstrip().startswith("#") and not started:
            continue
        if not line.strip():
            if started:
                break
            continue
        started = True
        para.append(line)
    return "\n".join(para)


def remember(event, state):
    """Note the starting point. Compaction and resume continue the same piece of work, so they keep the old one."""
    path = _common.session_file(event)
    if not path or (event.get("source") in ("resume", "compact") and os.path.isfile(path)):
        return
    _common.write_mark(path, _common.state_mark(state))
    folder, limit = os.path.dirname(path), time.time() - KEEP_DAYS * 86400
    for name in os.listdir(folder)[:500]:
        p = os.path.join(folder, name)
        if name.endswith(".txt") and os.path.getmtime(p) < limit:
            os.remove(p)


def main():
    event = _common.read_event()
    if event is None:
        sys.stderr.write("session_start: no usable hook input; using the working directory.\n")
        event = {}
    base = _common.event_cwd(event)
    state_path = os.path.join(base, "STATE.md")
    if not os.path.isfile(state_path):
        print("No Pavedline project in this directory. /pavedline:start creates one.")
        sys.exit(0)
    product = first_paragraph(_common.read_text(os.path.join(base, "PRODUCT.md"))) or "(PRODUCT.md is empty)"
    state = _common.read_text(state_path).rstrip("\n")
    waiting = [l for l in _common.read_text(os.path.join(base, "WAITING.md")).split("\n") if l.startswith("- F")]
    step, nxt = _common.state_field(state, "STEP"), _common.state_field(state, "NEXT")
    old = _common.needs_upgrade(base)
    out = [
        "Pavedline project state",
        "NEXT: " + _common.clean(nxt or "(none recorded)", 600),
        "Rule: one piece of work in this session (one step, or one slice while building). Then record it, commit, "
        "print the closing block with `Next command:` and stop.",
        "Product: " + clip(product),
        "--- STATE.md ---",
        clip(state),
        "--- WAITING.md (open items) ---",
        clip("\n".join(waiting)) if waiting else "(none)",
    ]
    shown = ["Pavedline · " + _common.clean(step or "no step recorded", 80), "Next: " + _common.clean(nxt or "?", 300),
             "Next command: /pavedline:continue"]
    if old:
        note = "This project was made with an older Pavedline. Run /pavedline:upgrade once (it changes no code)."
        out.append(note)
        shown.append(note)
    try:
        remember(event, state)
    except OSError:
        pass  # only the end-of-piece message is lost
    print(json.dumps({"systemMessage": "\n".join(shown), "hookSpecificOutput": {
        "hookEventName": "SessionStart", "additionalContext": "\n".join(out)[:9900]}}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
