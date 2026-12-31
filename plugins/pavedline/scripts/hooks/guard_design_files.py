#!/usr/bin/env python3
"""PreToolUse guard for the Penpot connector: its reading tools can also save a file anywhere (`outputPath`). A picture or
the tokens may be saved under the product's docs/design/ only, and the design-verifier, which only reads, saves nothing."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402


def main():
    event = _common.read_event() or {}
    ti = event.get("tool_input")
    if not isinstance(ti, dict) or ti.get("outputPath") is None:
        _common.allow()
    if str(event.get("agent_type") or "").split(":")[-1] == "design-verifier":
        _common.block("Pavedline: the design-verifier only reads. Call this again without outputPath.")
    base = os.path.realpath(_common.project_dir(event))
    target = ti["outputPath"]
    allowed = os.path.join(base, "docs", "design") + os.sep
    if not isinstance(target, str) or target.startswith("~") or not os.path.realpath(os.path.join(base, target)).startswith(allowed):
        _common.block("Pavedline: design files are saved under docs/design/ of the product only. Choose a full path there.")
    _common.allow()


if __name__ == "__main__":
    main()
