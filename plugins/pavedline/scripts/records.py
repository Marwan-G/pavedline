#!/usr/bin/env python3
"""Keep a Pavedline project's records small enough to read at the start of every session.

Usage: records.py check                 sizes against the limits, and WAITING.md lines without a kind; exit 1 when there is one
       records.py index [--check]       write decisions/INDEX.md, one line per decision (--check: exit 1 when stale)
       records.py archive-state         copy STATE.md, unchanged, to docs/archive/ before shortening it
       all take --repo DIR (default: the current directory)
Standard library only.
"""
import argparse
import datetime
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "hooks"))
import _common  # noqa: E402

CARRIED_MAX = 10
WHOLE_FILE_MAX = 20000  # characters; a bigger record is searched, never read whole
INDEX = "decisions/INDEX.md"
KINDS = ("account", "money", "key", "approval", "production", "taste")  # what only a person can give (finish rules)
SEARCHED = ("GLOSSARY.md", "SYSTEM-GUARDRAILS.md", "WAITING.md", "docs/business/VISION.md", INDEX)
TITLE = re.compile(r"^#\s+(?:(?:ADR[- ]?)?\d{4}\s*[.:·—-]*\s*)?(.+)$", re.MULTILINE)
STATUS = re.compile(r"^[-*\s]*Status\W*\s(.+)$", re.MULTILINE | re.IGNORECASE)
HEAD = """# Decisions, one line each

Made by `records.py index`; do not edit. Read this list, then open only the decisions your step or slice needs.

"""


def text_of(path):
    return _common.read_text(str(path))


def index_text(repo):
    rows = []
    for p in sorted((repo / "decisions").glob("[0-9][0-9][0-9][0-9]-*.md")):
        if p.name.startswith("0000-"):
            continue
        body = _common.read_text(str(p), 4000)
        title, status = TITLE.search(body), STATUS.search(body)
        rows.append("- %s · %s · %s" % (
            p.name[:4], _common.clean(title.group(1) if title else p.stem[5:], 100),
            _common.clean(re.split(r"[;(]", status.group(1))[0] if status else "no status", 50)))
    return HEAD + "".join(r + "\n" for r in rows)


def carried_items(state):
    """Items under LEFT BEHIND: the list lines after it, up to the next FIELD."""
    m = re.search(r"^LEFT BEHIND:(.*?)(?=^[A-Z][A-Z ]+:|\Z)", state, re.MULTILINE | re.DOTALL)
    return [x for x in (m.group(1).splitlines() if m else []) if re.match(r"\s*[-*] ", x) and "red or unrun tests" not in x]


def problems(repo):
    """(over, search): limits broken, and records too big to read whole."""
    state = text_of(repo / "STATE.md")
    over, search = [], []
    n, longest = _common.count_lines(state), _common.longest_line(state)
    if n > _common.STATE_LINES:
        over.append("STATE.md has %d lines (limit %d)" % (n, _common.STATE_LINES))
    if longest > _common.STATE_LINE_CHARS:
        over.append("STATE.md has a line of %d characters (limit %d)" % (longest, _common.STATE_LINE_CHARS))
    if len(state) > _common.STATE_CHARS:
        over.append("STATE.md has %d characters (limit %d)" % (len(state), _common.STATE_CHARS))
    carried = len(carried_items(state))
    if carried > CARRIED_MAX:
        over.append("STATE.md has %d carried items (limit %d): close or drop some before a new wave" % (carried, CARRIED_MAX))
    if _common.count_lines(text_of(repo / "CLAUDE.md")) > 150:
        over.append("CLAUDE.md is over 150 lines")
    for rel in SEARCHED:
        size = len(text_of(repo / rel))
        if size > WHOLE_FILE_MAX:
            search.append("%s (%d characters, about %d tokens)" % (rel, size, size // 4))
    return over, search


def waiting_without_kind(repo):
    """Ids of the open lines in WAITING.md (`- F7 · kind · what ...`) whose kind is missing or not one of KINDS."""
    out = []
    for line in text_of(repo / "WAITING.md").splitlines():
        if line.startswith("- F"):
            parts = [x.strip() for x in line[2:].split("·")]
            if len(parts) < 2 or parts[1].lower() not in KINDS:
                out.append(_common.clean(parts[0].split(" ")[0], 20))
    return out


def kind_line(ids):
    shown = ", ".join(ids[:20]) + (" and %d more" % (len(ids) - 20) if len(ids) > 20 else "")
    return "waiting without a kind: %s (%s or %s)" % (shown, ", ".join(KINDS[:-1]), KINDS[-1])


def archive_state(repo):
    folder = repo / "docs/archive"
    folder.mkdir(parents=True, exist_ok=True)
    base, n = "state-%s" % datetime.date.today().isoformat(), 1
    data = (repo / "STATE.md").read_bytes()
    while True:
        dest = folder / ("%s%s.md" % (base, "" if n == 1 else "-%d" % n))
        try:
            with open(dest, "xb") as fh:  # x: never overwrites, never follows a link that is there
                fh.write(data)
            return dest
        except FileExistsError:
            n += 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "index", "archive-state"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args(argv)
    repo = pathlib.Path(args.repo)
    if not (repo / "STATE.md").is_file():
        print("error: no STATE.md in %s: not a Pavedline project" % repo, file=sys.stderr)
        return 2
    if args.command == "index":
        want, dest = index_text(repo), repo / INDEX
        if args.check:
            fresh = text_of(dest) == want
            print("ok: %s is current" % INDEX if fresh else "stale: run records.py index")
            return 0 if fresh else 1
        if dest.is_symlink():
            print("error: %s is a link" % INDEX, file=sys.stderr)
            return 2
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(want, encoding="utf-8")
        print("wrote %s: %d decisions" % (INDEX, want.count("\n- ")))
        return 0
    if args.command == "archive-state":
        print("archived: " + os.path.relpath(archive_state(repo), repo))
        return 0
    over, search = problems(repo)
    for line in over:
        print("over: " + line)
    for line in search:
        print("search, do not read whole: " + line)
    kindless = waiting_without_kind(repo)
    if kindless:
        print(kind_line(kindless))
    if not over and not kindless:
        print("ok: the records fit")
    return 1 if over or kindless else 0


if __name__ == "__main__":
    sys.exit(main())
