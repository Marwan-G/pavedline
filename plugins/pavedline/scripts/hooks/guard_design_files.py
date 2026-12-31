#!/usr/bin/env python3
"""PreToolUse guard for the Penpot connector: some of its tools can save files anywhere (`outputPath`, `dir`). A picture or
the tokens may be saved under the product's docs/design/ only, and the design-verifier, which only reads, saves nothing."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402


def main():
    event = _common.read_event() or {}
    ti = event.get("tool_input")
    places = {k: ti[k] for k in ("outputPath", "dir") if ti.get(k) is not None} if isinstance(ti, dict) else {}
    if not places:
        _common.allow()
    if str(event.get("agent_type") or "").split(":")[-1] == "design-verifier":
        _common.block("Pavedline: the design-verifier only reads. Call this again without outputPath and dir.")
    base = os.path.realpath(_common.project_dir(event))
    allowed = os.path.join(base, "docs", "design") + os.sep
    for kind, target in places.items():
        if isinstance(target, str) and not target.startswith("~"):
            # the dots first and the links after, as the connector itself reads a path
            real = os.path.realpath(os.path.normpath(os.path.join(base, target))) + (os.sep if kind == "dir" else "")
            if real.startswith(allowed):
                continue
        _common.block("Pavedline: design files are saved under docs/design/ of the product only. Choose a full path there.")
    _common.allow()


if __name__ == "__main__":
    main()
