#!/usr/bin/env python3
"""Deploy a merged pull request to the local cluster with the checks its description names.

Usage: deploy_pr.py <pull request number> <project> [--apps a,b] [--approved CODE] [--repo DIR]

It reads the `Post-deploy check:` lines itself and hands them to scripts/deploy_local.sh as arguments, so text from a
pull request never passes through a shell or through an agent's hands. The description, its author and everyone who edited it come
from one GitHub request. When all of them are the logged-in user and it is not a fork, it deploys. Otherwise it prints the
lines and a code, and exits 3: a person reads them, and `--approved CODE` runs exactly those lines and no others.
Exit: 1 the lines could not be read, 2 wrong call or a rejected line, 3 waits for a go, else the deploy's own.
Standard library only.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "hooks"))
import _common  # noqa: E402

QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  viewer { login }
  repository(owner: $owner, name: $name) { pullRequest(number: $number) {
    author { login } isCrossRepository body
    userContentEdits(first: 100) { totalCount nodes { editor { login } } } } } }"""
FIELD = "Post-deploy check:"
MAX_LINE = 600


def read_pr(repo, number):
    r = subprocess.run(["gh", "api", "graphql", "-f", "query=" + QUERY, "-F", "owner={owner}", "-F", "name={repo}",
                        "-F", "number=%d" % number], cwd=repo, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise ValueError(_common.clean(r.stderr, 300) or "gh failed")
    data = json.loads(r.stdout)["data"]
    return data["viewer"]["login"], data["repository"]["pullRequest"]


def why_ask(me, pr):
    """Why a person has to read the lines first, or None when all of the text is the user's own."""
    author = (pr["author"] or {}).get("login")
    if not me or author != me:
        return "written by %s" % (author or "an unknown author")
    if pr["isCrossRepository"] is not False:
        return "from a fork"
    edits = pr["userContentEdits"]
    if not edits:
        return "read without its edit history"
    editors = [((e or {}).get("editor") or {}).get("login") for e in edits["nodes"]]
    others = sorted({e or "an unknown account" for e in editors if e != me})
    if others:
        return "edited by " + ", ".join(others)
    if edits["totalCount"] != len(editors):
        return "edited too often to see by whom"
    return None


def check_lines(body):
    """The lines of the one `Post-deploy check:` field: the rest of its line and what follows, up to an empty line."""
    lines = re.sub(r"<!--.*?-->", "", body or "", flags=re.S).splitlines()
    at = [i for i, l in enumerate(lines) if l.strip().startswith(FIELD)]
    if len(at) != 1:
        raise ValueError("the description has %d `%s` fields, not one" % (len(at), FIELD))
    out = []
    for line in [lines[at[0]].strip()[len(FIELD):]] + lines[at[0] + 1:]:
        line = re.sub(r"^[-*] ", "", line.strip()).strip()
        if len(line) > 1 and line[0] == line[-1] == "`":
            line = line[1:-1]
        if line.startswith("#") or (not line and out):
            break
        if line:
            out.append(line)
    if max(map(len, out), default=0) > MAX_LINE:   # a person must see all of what runs
        raise ValueError("a line is longer than %d characters" % MAX_LINE)
    if not out:
        raise ValueError("the `%s` field is empty" % FIELD)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pr")
    ap.add_argument("project")
    ap.add_argument("--apps")
    ap.add_argument("--approved", metavar="CODE")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[1-9][0-9]{0,8}", args.pr):
        print("error: the pull request is a number", file=sys.stderr)
        return 2
    repo = pathlib.Path(args.repo).resolve()
    try:
        me, pr = read_pr(repo, int(args.pr))
        ask = why_ask(me, pr)
        lines = check_lines(pr["body"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        print("error: the checks of pull request %s could not be read (%s: %s)" % (args.pr, type(e).__name__, _common.clean(str(e), 300)), file=sys.stderr)
        return 1
    print("checks of pull request %s:" % args.pr)
    for line in lines:
        print("  " + _common.clean(line, MAX_LINE))
    code = hashlib.sha256("\n".join(lines).encode("utf-8", "replace")).hexdigest()[:12]
    if ask and args.approved != code:
        print("not run: the text was %s. A person reads the lines above; after their go, add: --approved %s" % (ask, code))
        return 3
    if lines[0].lower().startswith("none"):
        print("none: nothing to deploy")
        return 0
    cmd = [str(repo / "scripts/deploy_local.sh"), args.project]
    if args.apps:
        cmd += ["--apps", args.apps]
    for line in lines:
        cmd += ["--check", line]
    sys.stdout.flush()
    try:
        os.execv(cmd[0], cmd)   # arguments, never a shell
    except (OSError, ValueError) as e:
        print("error: cannot run scripts/deploy_local.sh: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
