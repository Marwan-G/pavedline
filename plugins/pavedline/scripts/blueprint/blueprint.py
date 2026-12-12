#!/usr/bin/env python3
"""Show what Pavedline will build, and take the step-0 answers, in a page on this machine.

  blueprint.py                        open the page, wait, write docs/business/BLUEPRINT.json
  blueprint.py --check                say whether a page can be opened here (exit 0 yes, 3 no)
  blueprint.py --svg DIR              write the two README pictures

Run it from the repository root. It listens on 127.0.0.1 only, behind a random address, loads nothing from the
internet, writes one file inside the project and stops. Standard library only.

Exit codes: 0 approved · 2 bad arguments · 3 no page can be opened here · 4 the user prefers the chat · 5 timed out
"""
import argparse
import datetime
import http.server
import json
import os
import pathlib
import re
import secrets
import shutil
import sys
import tempfile
import threading
import webbrowser

import diagram

HERE = pathlib.Path(__file__).resolve().parent
OUT = "docs/business/BLUEPRINT.json"
MAX_BODY = 64 * 1024
MAX_TEXT = 2000
NAME_RE = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
COMPLIANCE_KEYS = ("data", "countries", "rules")
TOOLS = ("git", "docker", "colima", "kind", "kubectl", "helm")


def load_catalog():
    return json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))


def can_open(env, platform):
    """(True, "") when a person can see a page on this machine, else (False, why)."""
    if env.get("CI"):
        return False, "this is a CI run"
    if env.get("CLAUDE_CODE_REMOTE") == "true":
        return False, "this session runs in the cloud, not on your machine"
    if env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return False, "this is a headless run"
    if env.get("SSH_CONNECTION"):
        return False, "this is an SSH session"
    if platform.startswith("linux") and not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        return False, "this machine has no desktop"
    return True, ""


def safe_out(root):
    """The one file this script writes, refused when a symlink would carry the write out of the project."""
    root = pathlib.Path(root).resolve()
    p = root / OUT
    if p.resolve() != p:
        raise ValueError(OUT + " or a folder above it is a symlink")
    return p


def block_names(catalog):
    """{"local/mail": "On your machine, Pretend email"}: the two pictures reuse ids for different blocks."""
    return {"%s/%s" % (view, n["id"]): "%s, %s" % (v["title"], n["title"])
            for view, v in catalog["views"].items() for n in v["nodes"]}


def found_runtime(which):
    """The container runtime already on this machine, so the page recommends that one; None keeps the default."""
    if which("colima"):
        return None
    return "orbstack" if which("orb") else "docker-desktop" if which("docker") else None


def _short_text(v):
    return isinstance(v, str) and len(v) <= MAX_TEXT


def validate(p, catalog):
    """(record, errors). Missing answers take the recommended default."""
    if not isinstance(p, dict):
        return None, ["the answer is not an object"]
    errors = []
    for k in ("answers", "custom", "notes", "compliance"):
        if not isinstance(p.get(k, {}), dict):
            return None, [k + " is not an object"]
    name, product = p.get("name"), p.get("product")
    if not (_short_text(product) and product.strip()):
        errors.append("Say what you are building, in up to %d characters." % MAX_TEXT)
    if not (isinstance(name, str) and len(name) <= 40 and NAME_RE.fullmatch(name)):
        errors.append("The short name needs lower-case letters, digits and single hyphens, like late-invoices.")
    choices = {c["id"]: c for c in catalog["choices"]}
    given, custom, answers, changed = p.get("answers", {}), p.get("custom", {}), {}, []
    errors += ["Unknown choice: %.40s" % k for k in list(given) + list(custom) if k not in choices]
    for cid, c in choices.items():
        if any(answers.get(k) in vals for k, vals in c.get("unless", {}).items()):
            continue
        ids = [o["id"] for o in c["options"]]
        v = given.get(cid, c["default"])
        if v is None:
            errors.append("%s Please choose one answer." % c["title"])
            continue
        if c.get("multi"):
            if not isinstance(v, list) or any(x not in ids for x in v):
                errors.append("Not an option for %s." % c["title"])
                continue
            v = [i for i in ids if i in v or i in c.get("always", [])]
        elif not isinstance(v, str) or v not in ids:
            errors.append("Not an option for %s." % c["title"])
            continue
        if v == "other" and not (_short_text(custom.get(cid)) and custom[cid].strip()):
            errors.append("Name your own choice for %s." % c["title"])
        answers[cid] = v
        if c["default"] is not None and v != c["default"]:
            changed.append(cid)
    nodes = block_names(catalog)
    notes = {}
    for k, v in p.get("notes", {}).items():
        if k not in nodes or not _short_text(v):
            errors.append("A note is too long or belongs to nothing: %.40s" % k)
        elif v.strip():
            notes[k] = v.strip()
    comp = {}
    for k, v in p.get("compliance", {}).items():
        if k not in COMPLIANCE_KEYS or not _short_text(v):
            errors.append("Not a compliance answer: %.40s" % k)
        elif v.strip():
            comp[k] = v.strip()
    if errors:
        return None, errors
    return {
        "version": catalog["version"], "name": name, "product": product.strip(), "pace": answers["pace"],
        "answers": answers, "changed": changed,
        "custom": {k: v.strip() for k, v in custom.items() if answers.get(k) == "other"},
        "compliance": comp if answers["compliance"] == "yes" else {}, "notes": notes,
    }, []


def build_page(catalog, prefill, token, tools):
    data = {"catalog": catalog, "prefill": prefill, "token": token, "tools": tools, "maxText": MAX_TEXT}
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    page = (HERE / "page.html").read_text(encoding="utf-8")
    for view in catalog["views"]:
        page = page.replace("<!--SVG:%s-->" % view, diagram.render(view, catalog))
    return page.replace("/*DATA*/null", safe)


def write_file(out, text):
    """Replace the file in one step. A symlink in its place is replaced, never followed."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=".blueprint-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, out)
    except BaseException:
        os.unlink(tmp)
        raise


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.timeout = 30
        super().setup()

    def _send(self, code, body, kind):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json")

    def _own_host(self):
        # a page on another site must not reach this server through a name that points at 127.0.0.1
        return self.headers.get("Host") == "127.0.0.1:%d" % self.server.server_address[1]

    def do_GET(self):
        if not self._own_host():
            return self._json(403, {"errors": ["wrong host"]})
        if self.path != "/%s/" % self.server.token:
            return self._json(404, {"errors": ["not found"]})
        self._send(200, build_page(self.server.catalog, self.server.prefill, self.server.token, self.server.tools), "text/html")

    def do_POST(self):
        if not self._own_host() or self.headers.get("Origin") != "http://127.0.0.1:%d" % self.server.server_address[1]:
            return self._json(403, {"errors": ["wrong origin"]})
        if self.path != "/%s/submit" % self.server.token:
            return self._json(404, {"errors": ["not found"]})
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdigit()):
            return self._json(411, {"errors": ["length required"]})
        if int(length) > MAX_BODY:
            self.close_connection = True
            return self._json(413, {"errors": ["too much text"]})
        try:
            p = json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, RecursionError):
            return self._json(400, {"errors": ["not valid JSON"]})
        chat = isinstance(p, dict) and p.get("action") == "chat"
        record, errors = (None, []) if chat else validate(p, self.server.catalog)
        if errors:
            return self._json(400, {"errors": errors})
        with self.server.lock:
            if self.server.outcome:
                return self._json(409, {"errors": ["This blueprint was already answered. Ask Claude to open it again."]})
            if record:
                record["approved_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                try:
                    write_file(self.server.out, json.dumps(record, ensure_ascii=False, indent=2) + "\n")
                except OSError as e:
                    return self._json(500, {"errors": ["Could not write the file: %s" % e.strerror]})
            self.server.outcome, self.server.record = "chat" if chat else "approved", record
        try:
            self._json(200, {"ok": True})
        except OSError:
            pass  # the tab closed before the reply; the answer is saved and still counts
        finally:
            self.server.done.set()


def make_server(out, catalog, prefill, tools=None):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    srv.out, srv.catalog, srv.prefill, srv.tools = out, catalog, prefill, tools or {}
    srv.token, srv.outcome, srv.record = secrets.token_urlsafe(16), None, None
    srv.lock, srv.done = threading.Lock(), threading.Event()
    return srv


def summary(record, catalog):
    by = {c["id"]: c for c in catalog["choices"]}

    def one_line(v):
        return " ".join(v.split())

    def label(cid):
        v = record["answers"][cid]
        names = {o["id"]: o["label"] for o in by[cid]["options"]}
        return ", ".join(names[x] for x in v) if isinstance(v, list) else one_line(record["custom"].get(cid, names[v]))
    lines = ["Product: " + one_line(record["product"]), "Name: " + record["name"]]
    lines += ["%s %s: %s" % ("chosen " if by[cid]["default"] is None else "changed" if cid in record["changed"] else "kept   ", by[cid]["title"], label(cid))
              for cid in record["answers"]]
    lines += ["compliance %s: %s" % (k, one_line(v)) for k, v in record["compliance"].items()]
    lines += ["OPINION on %s: %s" % (block_names(catalog)[k], one_line(v)) for k, v in record["notes"].items()]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefill", help="a JSON file with proposed name, product and answers")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to wait for the answer")
    ap.add_argument("--no-open", action="store_true", help="print the address, do not open the browser")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--svg", metavar="DIR")
    args = ap.parse_args(argv)
    catalog = load_catalog()
    if args.svg:
        folder = pathlib.Path(args.svg).resolve()
        if pathlib.Path.cwd().resolve() not in folder.parents or not folder.is_dir():
            print("error: --svg needs a folder inside this project", file=sys.stderr)
            return 2
        for view in catalog["views"]:
            write_file(folder / ("blueprint-%s.svg" % view), diagram.render(view, catalog))
        return 0
    ok, why = can_open(os.environ, sys.platform)
    if args.check or not (ok or args.no_open):
        print("a page can be opened here" if ok else "no page: %s. Ask the questions in the chat." % why)
        return 0 if ok else 3
    try:
        out = safe_out(os.getcwd())
        source = pathlib.Path(args.prefill) if args.prefill else (out if out.is_file() else None)
        if source and (source.suffix != ".json" or source.stat().st_size > MAX_BODY):
            raise ValueError("the prefill must be a .json file of at most %d KB" % (MAX_BODY // 1024))
        prefill = json.loads(source.read_text(encoding="utf-8")) if source else {}
        if not isinstance(prefill, dict):
            raise ValueError("the prefill file is not a JSON object")
    except (OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    runtime = found_runtime(shutil.which)
    if runtime and not source:
        prefill = {"answers": {"runtime": runtime}}
    srv = make_server(out, catalog, prefill, {t: shutil.which(t) is not None for t in TOOLS})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/%s/" % (srv.server_address[1], srv.token)
    print("Blueprint: " + url, flush=True)
    if not args.no_open:
        webbrowser.open(url)
    srv.done.wait(args.timeout)
    srv.shutdown()
    srv.server_close()
    if srv.outcome == "approved":
        print("Approved. Written to %s\n%s" % (OUT, summary(srv.record, catalog)))
        return 0
    if srv.outcome == "chat":
        print("The user prefers to answer in the chat.")
        return 4
    print("No answer in %d seconds." % args.timeout)
    return 5


if __name__ == "__main__":
    sys.exit(main())
