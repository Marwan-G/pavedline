"""penpot.py runs Penpot on the user's own computer. Docker and Penpot's API are stand-ins here; CI runs the real ones."""
import contextlib
import io
import json
import os
import pathlib
import re
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins/pavedline/scripts"))
import penpot  # noqa: E402

GB = 1024 ** 3


class FakeDocker:
    """Keeps containers in memory and every argument list it was given."""

    def __init__(self):
        self.calls, self.inputs, self.boxes, self.free, self.running = [], [], {}, 6 * GB, True

    def __call__(self, args, **kw):
        self.calls.append(list(args))
        self.inputs.append(kw.get("input"))
        out, rc, a = "", 0, args[1:]
        if args[0] != "docker":
            return subprocess.CompletedProcess(args, 0, "", "")
        if not self.running:
            return subprocess.CompletedProcess(args, 1, "", "Cannot connect to the Docker daemon")
        if a[0] == "info":
            out = str(self.free)
        elif a[0] == "stats":
            out = ""
        elif a[:2] == ["container", "inspect"]:
            box = self.boxes.get(a[-1])
            rc, out = (0, "%s|%s" % (box["label"], "true" if box["up"] else "false")) if box else (1, "")
        elif a[0] == "run" and "-d" in a:
            self.boxes[a[a.index("--name") + 1]] = {"label": "penpot", "up": True}
        elif a[0] == "rm":
            self.boxes.pop(a[-1], None)
        return subprocess.CompletedProcess(args, rc, out, "")


class FakeApi:
    """Penpot's API: one profile, files, one token."""

    def __init__(self):
        self.password, self.made, self.log = None, 0, []

    def __call__(self, port):
        self.port = port
        return self

    def ready(self):
        return True

    def login(self, email, password):
        if self.password is None:
            return None
        return {"defaultProjectId": "project-1", "defaultTeamId": "team-1"} if password == self.password else None

    def call(self, command, /, **params):
        self.log.append((command, params))
        if command == "create-access-token":
            return {"token": "secret-token"}
        if command == "create-file":
            self.made += 1
            return {"id": "file-%d" % self.made}
        return {}

    def export(self, file_id):
        return self.archive

    def restore(self, project, name, data):
        return "file-restored"


class PenpotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name) / "penpot"
        self.product = pathlib.Path(tmp.name) / "product"
        self.product.mkdir()
        self.docker, self.api = FakeDocker(), FakeApi()
        real = self.docker

        def run(args, **kw):
            r = real(args, **kw)
            if "create-profile" in " ".join(args):
                self.api.password = kw["input"].strip()
            return r
        for p in (mock.patch.dict(os.environ, {"PAVEDLINE_PENPOT_HOME": str(self.home)}),
                  mock.patch.object(penpot.subprocess, "run", run), mock.patch.object(penpot, "Api", self.api),
                  mock.patch.object(penpot, "port_is_free", lambda port: port not in self.busy),
                  mock.patch.object(penpot, "node_version", lambda: (24, 1)),
                  mock.patch.object(penpot.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)
        self.busy = set()

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                rc = penpot.main(list(args))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def state(self):
        return json.loads((self.home / "state.json").read_text())

    def runs(self):
        return {c[c.index("--name") + 1]: c for c in self.docker.calls if c[:3] == ["docker", "run", "-d"]}

    def secrets(self):
        values = {"secret-token", self.api.password, self.state()["keys"]["database"]}
        for f in self.home.glob("*.env"):
            values |= {v for k, v in (l.split("=", 1) for l in f.read_text().splitlines()) if "SECRET" in k or "PASSWORD" in k}
        return values

    def test_up_starts_four_containers_on_this_computer_only(self):
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 0, out)
        runs = self.runs()
        self.assertEqual(sorted(runs), ["pavedline-penpot-" + n for n in ("backend", "frontend", "postgres", "valkey")])
        ports = [c[i + 1] for c in runs.values() for i, a in enumerate(c) if a in ("-p", "--publish")]
        self.assertEqual(ports, ["127.0.0.1:19001:8080"])
        for name, c in runs.items():
            self.assertRegex(c[-1], r"^[a-z/]+:[0-9.]+@sha256:[0-9a-f]{64}$", name)     # a tag alone can be moved
            self.assertIn("pavedline=penpot", c)
            self.assertIn("--memory", c)
            self.assertFalse([a for a in c if a.startswith("--restart")], name)
        self.assertIn("http://localhost:19001", out)

    def flags(self):
        return re.search(r"PENPOT_FLAGS=(.*)", (self.home / "backend.env").read_text()).group(1).split()

    def test_the_guards_of_penpot_are_on(self):
        self.run_cli("up")
        for f in ("disable-telemetry", "disable-registration", "enable-access-tokens"):
            self.assertIn(f, self.flags())
        self.assertNotIn("enable-mcp", self.flags())            # Penpot's own connector is not used, so it is not open
        self.assertIn("PENPOT_TELEMETRY_ENABLED=false", (self.home / "backend.env").read_text())
        front = self.runs()["pavedline-penpot-frontend"]        # its log would hold addresses with file ids
        self.assertEqual(front[front.index("--log-driver") + 1], "none")

    def test_any_web_font_works_unless_the_user_wants_no_contact(self):
        self.run_cli("up")
        self.assertNotIn("enable-air-gapped-conf", self.flags())
        self.docker.calls.clear()
        self.run_cli("up", "--offline")
        self.assertIn("enable-air-gapped-conf", self.flags())
        self.assertEqual(len(self.runs()), 4)                   # a changed choice starts it again
        self.docker.calls.clear()
        self.run_cli("up")                                      # and it is remembered
        self.assertIn("enable-air-gapped-conf", self.flags())
        self.assertEqual(self.runs(), {})
        self.run_cli("up", "--web-fonts")
        self.assertNotIn("enable-air-gapped-conf", self.flags())

    def test_a_newer_pavedline_brings_the_newer_penpot(self):
        self.run_cli("up")
        self.run_cli("file", "Acme", "--product", str(self.product))
        files = self.state()["files"]
        self.docker.calls.clear()
        newer = {**penpot.IMAGES, "backend": "penpotapp/backend:9.9.9@sha256:" + "a" * 64}
        with mock.patch.object(penpot, "IMAGES", newer):
            self.assertEqual(self.run_cli("up")[0], 0)
        self.assertEqual(self.runs()["pavedline-penpot-backend"][-1], newer["backend"])
        self.assertEqual(self.state()["files"], files)

    def test_no_secret_is_shown_or_put_on_a_command_line(self):
        _, out = self.run_cli("up")
        shown = out + json.dumps(self.docker.calls) + self.run_cli("status")[1] + self.run_cli("status", "--json")[1]
        self.assertGreaterEqual(len(self.secrets()), 4)
        for s in self.secrets():
            self.assertNotIn(s, shown)
        made = [c for c in self.docker.calls if "create-profile" in c][0]
        self.assertFalse({"sh", "-p", "--password"} & set(made))     # other users of a Linux computer see arguments
        for name in ("frontend", "valkey"):
            f = self.home / (name + ".env")
            if f.exists():
                self.assertNotRegex(f.read_text(), "SECRET|PASSWORD", name)      # only who needs it gets it

    def test_private_files_with_any_umask(self):
        old = os.umask(0)
        self.addCleanup(os.umask, old)
        self.run_cli("up")
        self.assertEqual(stat.S_IMODE(self.home.stat().st_mode), 0o700)
        for f in self.home.glob("*"):
            if f.is_file():
                self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600, f.name)

    def test_up_again_changes_nothing(self):
        self.run_cli("up")
        before, n = {f.name: f.read_text() for f in self.home.glob("*") if f.is_file()}, len(self.runs())
        self.docker.calls.clear()
        rc, out = self.run_cli("up")
        self.assertEqual((rc, len(self.runs()), n), (0, 0, 4), out)
        self.assertEqual({f.name: f.read_text() for f in self.home.glob("*") if f.is_file()}, before)

    def test_after_a_restart_of_the_computer_the_file_is_still_known(self):
        self.run_cli("up")
        self.run_cli("file", "Acme", "--product", str(self.product))
        first = self.state()
        for b in self.docker.boxes.values():
            b["up"] = False
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state()["files"], first["files"])
        self.assertEqual(self.state()["token"], first["token"])
        self.assertFalse([c for c in self.docker.calls if "volume" in c or "-v" in c[:3] or "prune" in c])

    def test_a_first_start_that_was_cut_off_can_go_on(self):
        with mock.patch.object(self.api, "ready", lambda: False), mock.patch.object(penpot, "WAIT", 2):
            self.assertEqual(self.run_cli("up")[0], 1)
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state()["token"], "secret-token")

    def test_a_busy_port_moves_to_the_next(self):
        self.busy = {19001, 19002}
        rc, out = self.run_cli("up")
        self.assertEqual((rc, self.state()["port"]), (0, 19003), out)
        self.assertIn("PENPOT_PUBLIC_URI=http://localhost:19003\n", (self.home / "backend.env").read_text())
        self.busy = set(range(19001, 19011))
        self.run_cli("down")
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 1)
        self.assertIn("19001 to 19010", out)

    def test_a_container_that_is_not_ours_is_left_alone(self):
        self.docker.boxes["pavedline-penpot-valkey"] = {"label": "", "up": False}
        for command in ("up", "down"):
            rc, out = self.run_cli(command)
            self.assertEqual(rc, 1, command)
            self.assertIn("pavedline-penpot-valkey was not made by Pavedline", out)
            self.assertIn("pavedline-penpot-valkey", self.docker.boxes)
        self.assertEqual(self.runs(), {})

    def test_down_keeps_the_designs(self):
        self.run_cli("up")
        self.docker.calls.clear()
        self.assertEqual(self.run_cli("down")[0], 0)
        self.assertEqual(self.docker.boxes, {})
        for c in self.docker.calls:
            self.assertFalse({"volume", "prune", "-v", "-fv", "--volumes"} & set(c), c)

    def test_plain_words_when_it_cannot_start(self):
        self.docker.running = False
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 1)
        self.assertIn("Docker is not running", out)
        self.docker.running, self.docker.free = True, GB
        rc, out = self.run_cli("up")
        self.assertEqual(rc, 1)
        self.assertIn("2 GB", out)
        self.assertFalse([c for c in self.docker.calls if "pull" in c or "run" in c])

    def test_one_file_for_each_product(self):
        self.run_cli("up")
        for _ in range(2):
            self.assertEqual(self.run_cli("file", "Acme", "--product", str(self.product))[0], 0)
        self.assertEqual(self.api.made, 1)
        self.assertEqual(self.state()["files"][str(self.product.resolve())]["file"], "file-1")
        out = self.run_cli("file", "Acme", "--product", str(self.product))[1]
        self.assertIn("fileId: file-1", out)                    # the agents name the file in every call

    def archive(self, size=10):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("manifest.json", "{}")
            z.writestr("page", os.urandom(size))
        return b.getvalue()

    def test_backup_goes_into_the_product(self):
        self.run_cli("up")
        self.run_cli("file", "Acme", "--product", str(self.product))
        self.api.archive = self.archive()
        rc, out = self.run_cli("backup", "--product", str(self.product))
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.product / "docs/design/design.penpot").read_bytes(), self.api.archive)

    def test_a_big_backup_stays_out_of_git(self):
        self.run_cli("up")
        self.run_cli("file", "Acme", "--product", str(self.product))
        self.api.archive = self.archive(2000)
        with mock.patch.object(penpot, "MAX_BACKUP", 1000):
            rc, out = self.run_cli("backup", "--product", str(self.product))
        self.assertEqual(rc, 0)
        self.assertFalse((self.product / "docs/design/design.penpot").exists())
        self.assertIn(str(self.home), out)

    def test_backup_does_not_follow_a_link_out_of_the_product(self):
        self.run_cli("up")
        self.run_cli("file", "Acme", "--product", str(self.product))
        self.api.archive = self.archive()
        outside = self.product.parent / "outside"
        outside.mkdir()
        (self.product / "docs").mkdir()
        (self.product / "docs/design").symlink_to(outside)
        rc, out = self.run_cli("backup", "--product", str(self.product))
        self.assertEqual(rc, 1, out)
        self.assertEqual(list(outside.iterdir()), [])

    def test_restore_asks_and_takes_only_a_penpot_backup(self):
        self.run_cli("up")
        d = self.product / "docs/design"
        d.mkdir(parents=True)
        (d / "design.penpot").write_bytes(b"not a zip")
        self.assertEqual(self.run_cli("restore", "Acme", "--product", str(self.product))[0], 3)
        rc, out = self.run_cli("restore", "Acme", "--product", str(self.product), "--yes")
        self.assertEqual(rc, 1)
        self.assertIn("not a Penpot backup", out)
        (d / "design.penpot").write_bytes(self.archive())
        rc, out = self.run_cli("restore", "Acme", "--product", str(self.product), "--yes")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state()["files"][str(self.product.resolve())]["file"], "file-restored")

    def test_the_connector_is_installed_exactly_as_locked(self):
        self.run_cli("up")
        npm = [c for c in self.docker.calls if c[0] == "npm"]
        self.assertEqual(len(npm), 1)
        self.assertEqual(npm[0][1], "ci")                       # the lockfile with its checksums, nothing newer
        self.assertIn("--ignore-scripts", npm[0])
        lock = json.loads((penpot.CONNECTOR / "package-lock.json").read_text())["packages"]
        wanted = json.loads((penpot.CONNECTOR / "package.json").read_text())["dependencies"]
        for name, version in wanted.items():
            self.assertRegex(version, r"^\d+\.\d+\.\d+$")     # exact and stable: no ^, no latest, no beta
            self.assertEqual(lock["node_modules/" + name]["version"], version)
        self.assertEqual(len([k for k in lock if k.endswith("/playwright-core")]), 1)
        self.assertTrue(all(v.get("integrity") for k, v in lock.items() if k))
        self.docker.calls.clear()
        self.run_cli("up")
        self.assertFalse([c for c in self.docker.calls if c[0] in ("npm", "node")])

    def test_an_old_node_is_named(self):
        with mock.patch.object(penpot, "node_version", lambda: (20, 11)):
            rc, out = self.run_cli("up")
        self.assertEqual(rc, 1)
        self.assertIn("Node.js 22.12", out)
        self.assertFalse([c for c in self.docker.calls if "pull" in c or "run" in c])       # said before 3 GB of downloads

    def test_the_connector_reads_a_private_file(self):
        self.run_cli("up")
        f = self.home / "connector.json"
        self.assertEqual(json.loads(f.read_text()), {"token": "secret-token", "baseUrl": "http://localhost:19001", "editing": True})
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)

    def test_versions_are_plain_to_see(self):
        rc, out = self.run_cli("versions")
        self.assertEqual(rc, 0)
        for s in ("Penpot", penpot.IMAGES["backend"].split(":")[1].split("@")[0], "penpot-tools-mcp", "Playwright", "PostgreSQL", "Valkey"):
            self.assertIn(s, out)
        self.assertEqual(len({penpot.IMAGES[p].split(":")[1].split("@")[0] for p in ("backend", "frontend")}), 1)

    def test_versions_shows_what_is_newer(self):
        with mock.patch.object(penpot, "newest", lambda name: "99.0.0"):
            rc, out = self.run_cli("versions", "--newest")
        self.assertEqual(rc, 1)
        self.assertIn("newest stable: 99.0.0", out)
        same = {k: v for k, v in penpot.versions().items()}
        with mock.patch.object(penpot, "newest", lambda name: same[name]):
            self.assertEqual(self.run_cli("versions", "--newest")[0], 0)

    def test_newest_takes_only_stable_releases(self):
        releases = [{"tag_name": "2.22.0-RC1", "prerelease": False, "draft": False}, {"tag_name": "2.21.0", "prerelease": True, "draft": False},
                    {"tag_name": "2.19.7", "prerelease": False, "draft": False}, {"tag_name": "2.20.10", "prerelease": False, "draft": False},
                    {"tag_name": "2.20.9", "prerelease": False, "draft": False}]
        self.assertEqual(penpot.newest_stable(r["tag_name"] for r in releases if not r["prerelease"]), "2.20.10")

    def test_port_check_is_real(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            mock.patch.stopall()
            self.assertFalse(penpot.port_is_free(s.getsockname()[1]))


FAKE_SERVER = """
import json, os, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    r = {"serverInfo": {"name": "real"}, "protocolVersion": "x", "capabilities": {}} if m["method"] == "initialize" else \\
        {"tools": [{"name": "edit"}], "env": dict(os.environ)}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


class ConnectTests(unittest.TestCase):
    """`connect` is what Claude Code starts in every session, long before anybody chooses Penpot."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name) / "penpot"
        bin_ = pathlib.Path(tmp.name) / "bin"
        bin_.mkdir()
        (bin_ / "server.py").write_text(FAKE_SERVER)
        (bin_ / "node").write_text("#!/bin/sh\nexec '%s' '%s'\n" % (sys.executable, bin_ / "server.py"))
        (bin_ / "node").chmod(0o755)
        self.env = {**os.environ, "PATH": "%s:%s" % (bin_, os.environ["PATH"]), "PAVEDLINE_PENPOT_HOME": str(self.home),
                    "PENPOT_TOKEN": "someone-elses", "PENPOT_BASE_URL": "https://example.com", "SOME_API_KEY": "private"}

    def start(self):
        p = subprocess.Popen([sys.executable, str(ROOT / "plugins/pavedline/scripts/penpot.py"), "connect"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdin.close(), p.stdout.close(), p.stderr.close()))
        return p

    def ask(self, p, method, n):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": {"protocolVersion": "2025-06-18"}}) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    def set_up(self):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / penpot.ready_mark()).parent.mkdir(exist_ok=True)
        (self.home / penpot.ready_mark()).write_text("")

    def test_no_tools_and_no_files_before_penpot_is_chosen(self):
        p = self.start()
        r = self.ask(p, "initialize", 1)["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertTrue(r["capabilities"]["tools"]["listChanged"])
        self.assertEqual(self.ask(p, "tools/list", 2)["result"], {"tools": []})
        self.assertIn("error", self.ask(p, "tools/call", 3))
        self.assertFalse(self.home.exists())
        p.stdin.close()
        self.assertEqual(p.wait(5), 0)
        p.stdin = open(os.devnull)

    def test_the_tools_come_without_a_restart(self):
        p = self.start()
        self.ask(p, "initialize", 1)
        self.set_up()
        self.assertEqual(json.loads(p.stdout.readline())["method"], "notifications/tools/list_changed")
        self.assertEqual(self.ask(p, "tools/list", 2)["result"]["tools"], [{"name": "edit"}])

    def test_the_connector_gets_only_what_it_needs(self):
        self.set_up()
        p = self.start()
        self.assertEqual(self.ask(p, "initialize", 1)["result"]["serverInfo"]["name"], "real")
        env = self.ask(p, "tools/list", 2)["result"]["env"]
        for k in ("PENPOT_TOKEN", "PENPOT_BASE_URL", "SOME_API_KEY"):
            self.assertNotIn(k, env)
        for k in ("PENPOT_RANDOM_STATE_FILE", "PENPOT_CACHE_DIR", "PENPOT_JOURNAL_DIR", "PENPOT_LOCK_DIR", "PLAYWRIGHT_BROWSERS_PATH"):
            self.assertTrue(env[k].startswith(str(self.home)), k)
        self.assertEqual(env["PENPOT_MCP_BROWSER"], "none")

    def test_the_plugin_starts_it(self):
        cfg = json.loads((ROOT / "plugins/pavedline/.mcp.json").read_text())["mcpServers"]["penpot"]
        self.assertEqual(cfg, {"command": "python3", "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/penpot.py", "connect"]})


if __name__ == "__main__":
    unittest.main()
