#!/usr/bin/env python3
"""Check the real Penpot and its connector on this computer: set up, design, look, back up, restart, restore.

Usage: penpot_check.py         It refuses to run where Pavedline's Penpot already exists. CI runs it on Linux.
Exit: 0 all good, 1 something failed. Everything it makes is removed again, its two Docker volumes too.
"""
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "plugins/pavedline/scripts/penpot.py"
VOLUMES = ("pavedline-penpot-db", "pavedline-penpot-assets")
NETWORK = "pavedline-penpot"
STATES = ("empty", "loading", "error", "success")


class Connector:
    """Speaks to `penpot.py connect` the way Claude Code does."""

    def __init__(self, env):
        self.p = subprocess.Popen([sys.executable, str(SCRIPT), "connect"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        self.lines, self.n = queue.Queue(), 0
        threading.Thread(target=lambda: [self.lines.put(line) for line in self.p.stdout], daemon=True).start()
        self.ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "check", "version": "1"})
        self.send({"method": "notifications/initialized"})

    def send(self, message):
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.p.stdin.flush()

    def ask(self, method, **params):
        self.n += 1
        self.send({"id": self.n, "method": method, "params": params})
        while True:
            m = json.loads(self.lines.get(timeout=120))
            if m.get("id") == self.n and "method" not in m:
                return m["result"]

    def tools(self):
        return {t["name"] for t in self.ask("tools/list")["tools"]}

    def call(self, name, **args):
        r = self.ask("tools/call", name=name, arguments=args)
        text = "\n".join(c.get("text", "") for c in r["content"])
        check(not r.get("isError"), "%s works" % name, text[:500])
        return text, [c for c in r["content"] if c["type"] == "image"]


def check(ok, what, detail=""):
    if not ok:
        raise SystemExit("FAIL: %s\n%s" % (what, detail))
    print("ok: " + what, flush=True)


def made_here(volume, home):
    r = subprocess.run(["docker", "volume", "inspect", "--format", '{{index .Labels "pavedline.home"}}', volume], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == home


def main():
    listed = subprocess.run(["docker", "volume", "ls", "--quiet"], capture_output=True, text=True)
    if listed.returncode != 0:
        raise SystemExit("Docker does not answer. Nothing was done.")
    if set(VOLUMES) & set(listed.stdout.split()):
        raise SystemExit("A Penpot with designs is on this computer (%s). Nothing was done." % VOLUMES[0])
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "PAVEDLINE_PENPOT_HOME": d + "/penpot"}
        product = pathlib.Path(d) / "product"
        product.mkdir()

        def penpot(*args):
            r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)
            check(r.returncode == 0, "penpot.py " + args[0], r.stdout + r.stderr)
            return r.stdout

        connector = None
        try:
            connector = Connector(env)
            check(connector.tools() == set(), "no tools before Penpot is set up")
            start = time.time()
            penpot("up")
            print("   set up in %d s" % (time.time() - start))
            end = time.time() + 15          # Claude Code is told by a message; here we ask again
            while not connector.tools() and time.time() < end:
                time.sleep(1)
            check({"write_markup", "get_screenshot", "undo"} <= connector.tools(), "the tools come without a restart")
            file_id = re.search(r"fileId: (\S+)", penpot("file", "Check", "--product", str(product))).group(1)
            for mode, text, ground in (("light", "#111827", "#ffffff"), ("dark", "#f9fafb", "#0b1220")):
                connector.call("tokens", fileId=file_id, ops=[
                    {"op": "create-set", "name": mode, "tokens": [{"name": "color.text", "type": "color", "value": text}, {"name": "color.bg", "type": "color", "value": ground}]},
                    {"op": "create-theme", "group": "mode", "name": mode, "sets": [mode]}, {"op": "activate-theme", "theme": "mode/" + mode}])
            boards = "".join('<div data-name="Items %s" style="width:390px;height:300px;padding:24px;background:var(--color-bg, #fff)">'
                             '<h1 style="font:700 24px Lora;color:var(--color-text, #111)">Items: %s</h1></div>' % (s, s) for s in STATES)
            connector.call("write_markup", fileId=file_id, mode="import", markup=boards)
            ids = re.findall(r"^([0-9a-f]{8}) ", connector.call("find", fileId=file_id, selector={"name": "Items *"})[0], re.M)
            check(len(ids) == len(STATES), "every state is a board")
            text, images = connector.call("get_screenshot", fileId=file_id, shapeId=ids[0])
            check(images and "Rendered by Penpot" in text, "Penpot draws the picture", text)
            check("404" not in text, "the web font loads", text)
            penpot("backup", "--product", str(product))
            penpot("down")
            penpot("up")
            check("Items success" in connector.call("get_page_overview", fileId=file_id)[0], "the design is still there after a restart")
            copy = re.search(r"fileId: (\S+)", penpot("restore", "Copy", "--product", str(product), "--yes")).group(1)
            check(copy != file_id and "Items success" in connector.call("get_page_overview", fileId=copy)[0], "the backup makes the same design again")
        finally:
            if connector:
                connector.p.kill()
            if all(made_here(v, env["PAVEDLINE_PENPOT_HOME"]) for v in VOLUMES):      # never the designs of a real one
                subprocess.run([sys.executable, str(SCRIPT), "down"], env=env)
                subprocess.run(["docker", "volume", "rm", *VOLUMES], capture_output=True)
                subprocess.run(["docker", "network", "rm", NETWORK], capture_output=True)
            else:
                print("Nothing was removed: the volumes were not made by this check.")
    print("Penpot check: all good")


if __name__ == "__main__":
    main()
