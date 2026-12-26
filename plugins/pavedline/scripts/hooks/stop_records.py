#!/usr/bin/env python3
"""Stop hook. Two jobs, never blocking, failing open:
1. remind Claude to commit uncommitted record files;
2. when STEP, WAVE or NEXT moved since the session started and the records are committed, a piece of work ended: show
   the person the command that clears this window and starts the next piece. Said once per piece."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402


def finished(event, base):
    """The end-of-piece message, or ''."""
    path = _common.session_file(event)
    if not path:
        return ""
    state = _common.read_text(os.path.join(base, "STATE.md"), 200000)
    mark, before = _common.state_mark(state), _common.read_text(path, 200)
    if mark == before:
        return ""
    _common.write_mark(path, mark)
    if not before:
        return ""
    return ("Pavedline · this piece of work is finished and saved.\n"
            "Next: %s\n"
            "Next command: /pavedline-next   (clears this window, then starts it)\n"
            "If that command is missing: /clear, then /pavedline:continue"
            % _common.clean(_common.state_field(state, "NEXT") or "nothing recorded", 400))


def main():
    try:
        event = _common.read_event()
        if event is None or event.get("stop_hook_active"):
            sys.exit(0)
        base = _common.project_dir(event)
        if not os.path.isfile(os.path.join(base, "STATE.md")):
            sys.exit(0)
        files = _common.uncommitted_records(base)
        if not files:
            text = finished(event, base)
            if text:
                print(json.dumps({"systemMessage": text}, ensure_ascii=False))
            sys.exit(0)
        msg = ("Records not committed: %s. Commit them (the state skill: after every state change) "
               "or say why not." % ", ".join(files[:20]))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": msg}}))
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
