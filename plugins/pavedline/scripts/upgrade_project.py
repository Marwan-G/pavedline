#!/usr/bin/env python3
"""Bring a project started with an older Pavedline up to this version's way of working.

Usage: upgrade_project.py [--apply] [--repo DIR]

Without --apply it only reports. With --apply it ADDS record files and never changes, moves or deletes a file that is
there: .pavedline.json (the version), docs/CARRIED.md, decisions/INDEX.md. Product code, decisions, providers and the
current step stay as they are. It needs a clean git tree, so the whole upgrade is one commit that can be reverted.
Standard library only.
"""
import argparse
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "hooks"))
import _common  # noqa: E402
import records  # noqa: E402

TEMPLATES = HERE.parent / "templates"
CARRIED = "docs/CARRIED.md"


def dotted(v):
    return ".".join(map(str, v)) if v else "0.2.0 or older"


def blocked(repo, rel):
    """A link on the way to the file would carry the write out of the project."""
    p = repo / rel
    return p.is_symlink() or any((repo / a).is_symlink() for a in pathlib.Path(rel).parents)


def can_self_test(repo):
    """The parts that signing in and testing in a browser need are there, and the tests are not."""
    needs = ("apps/web/package.json", "services/api", "scripts/deploy_local.sh", "infra/k8s/apps/logto")
    return all((repo / p).exists() for p in needs) and not (repo / "scripts/journeys.sh").exists()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args(argv)
    repo = pathlib.Path(args.repo)

    def fail(msg):
        print("error: " + msg, file=sys.stderr)
        return 1

    if not (repo / "STATE.md").is_file():
        return fail("no STATE.md here: not a Pavedline project (/pavedline:start creates one)")
    have, want = _common.project_version(str(repo)), _common.plugin_version()
    if have > want:
        return fail("this project follows Pavedline %s, newer than the installed %s: update the plugin" % (dotted(have), dotted(want)))
    state = _common.read_text(str(repo / "STATE.md"))
    print("project: %s · plugin: %s" % (dotted(have), dotted(want)))
    print("you continue at: %s" % _common.clean(_common.state_field(state, "NEXT") or "(no NEXT recorded)", 300))

    new = {}
    if not (repo / CARRIED).exists():
        new[CARRIED] = (TEMPLATES / CARRIED).read_text(encoding="utf-8")
    if (repo / "decisions").is_dir() and not (repo / records.INDEX).exists():
        new[records.INDEX] = records.index_text(repo)
    if have < want:  # last: a project counts as upgraded only when everything else is in place
        new[_common.STAMP] = json.dumps({"version": dotted(want)}) + "\n"
    for rel in new:
        if blocked(repo, rel):
            return fail("%s is a link, or sits behind one" % rel)
        if (repo / rel).parent.exists() and not (repo / rel).parent.is_dir():
            return fail("%s is a file, and a folder is needed there" % pathlib.Path(rel).parent)
    if args.apply and new:
        r = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True)
        if r.returncode != 0 or r.stdout.strip():
            return fail("commit or stash your changes first, so the upgrade is one commit you can revert")
    for rel, text in new.items():
        if args.apply:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text, encoding="utf-8")
        print(("updated: " if args.apply and rel == _common.STAMP and have else "created: " if args.apply else "would create: ") + rel)
    over, search = records.problems(repo)
    for line in over:
        print("to shorten: " + line)
    for line in search:
        print("search, do not read whole: " + line)
    kindless = records.waiting_without_kind(repo)
    if kindless:
        print(records.kind_line(kindless))
    if can_self_test(repo):
        print("can add: self-testing, as one slice of work (sign-in and browser tests after every local deploy); nothing is added now")
    for p in sorted(x for x in TEMPLATES.rglob("*") if x.is_file()):
        rel = p.relative_to(TEMPLATES).as_posix()
        if rel not in new and not (repo / rel).exists() and rel != _common.STAMP:
            print("optional: %s (this version's starter has it; add it only if you want it)" % rel)
    if not new and not over and not kindless:
        print("up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
