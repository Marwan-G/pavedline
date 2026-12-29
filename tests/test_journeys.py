"""Journeys: the browser helper (apps/web/e2e/journeys/journey.ts), its Playwright config, and scripts/journeys.sh.

`Helper` runs the real helper in a real browser against a small local web server. It needs an installed web app, so it runs
in `scripts/starter_check.sh --stage unit`, which sets JOURNEYS_WEB_APP; elsewhere it is skipped.
"""
import http.server
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACK = ROOT / "plugins/pavedline/stacks/nextjs-fastapi"
WEB = PACK / "files/apps/web"
WEB_APP = os.environ.get("JOURNEYS_WEB_APP")

PAGE = '<!doctype html><html lang="en"><head><title>T</title></head><body><main><h1>T</h1>%s</main></body></html>'
PAGES = {
    "/ok": "<p>fine</p>",
    "/console": "<script>console.error('boom one')</script>",
    "/throws": "<script>setTimeout(() => { throw new Error('boom two') }, 0)</script>",
    "/noalt": '<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">',
    "/popup": '<a href="/console" target="_blank">open</a>',
}

HEAD = "import { expect, test } from './journey'\n"
OK = "  await page.goto('/ok')\n  await look(page, 'ok')\n"
SPECS = {
    "clean": HEAD + "test('clean', async ({ page, look }) => {\n%s})\n" % OK,
    "console": HEAD + "test('console', async ({ page, look }) => {\n  await page.goto('/console')\n  await look(page, 'a')\n})\n",
    "allowed": HEAD + "test('allowed', async ({ page, look, allowErrors }) => {\n  allowErrors(/boom one/, /other/)\n  await page.goto('/console')\n  await look(page, 'a')\n})\n",
    "allowed-other": HEAD + "test('allowed-other', async ({ page, look, allowErrors }) => {\n  allowErrors(/other/)\n  await page.goto('/console')\n  await look(page, 'a')\n})\n",
    "throws": HEAD + "test('throws', async ({ page, look }) => {\n  await page.goto('/throws')\n  await look(page, 'a')\n})\n",
    "popup": HEAD + "test('popup', async ({ page, look }) => {\n  await page.goto('/popup')\n  const opened = page.waitForEvent('popup')\n"
             "  await page.getByRole('link').click()\n  await (await opened).waitForLoadState()\n  await look(page, 'a')\n})\n",
    "noalt": HEAD + "test('noalt', async ({ page, look }) => {\n  await page.goto('/noalt')\n  await look(page, 'a')\n})\n",
    "nolook": HEAD + "test('nolook', async ({ page }) => {\n  await page.goto('/ok')\n  await expect(page.locator('h1')).toHaveText('T')\n})\n",
    "empty": HEAD + "test('empty', async () => {})\n",
    "session": HEAD + "test('session', async ({ openAs, look }) => {\n  const a = await openAs('user_a')\n  const b = await openAs('user_b')\n"
               "  await a.goto('/me')\n  await b.goto('/me')\n  await expect(a.locator('main')).toContainText('who=user_a')\n"
               "  await expect(b.locator('main')).toContainText('who=user_b')\n  await look(a, 'me')\n})\n",
    "session-console": HEAD + "test('session-console', async ({ openAs, look }) => {\n  const a = await openAs('user_a')\n"
                       "  await a.goto('/console')\n  await look(a, 'me')\n})\n",
    "session-early": HEAD + "test('session-early', async ({ openAs }) => {\n  const a = await openAs('user_a')\n  await a.goto('/ok')\n"
                     "  await expect(a.locator('h1')).toHaveText('no', { timeout: 100 })\n})\n",
    "nosession": HEAD + "test('nosession', async ({ openAs, look }) => {\n  await look(await openAs('user_z'), 'a')\n})\n",
}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path, self.headers.get("Cookie", "nobody") if self.path == "/me" else None)
        self.send_response(404 if body is None else 200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write((PAGE % (body or "missing")).encode())

    def log_message(self, *a):
        pass


@unittest.skipUnless(WEB_APP, "needs an installed web app: scripts/starter_check.sh --stage unit")
class Helper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = pathlib.Path(WEB_APP)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.tmp = pathlib.Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        for user in ("user_a", "user_b"):
            (cls.tmp / (user + ".json")).write_text(json.dumps({"origins": [], "cookies": [
                {"name": "who", "value": user, "domain": "127.0.0.1", "path": "/", "expires": -1, "httpOnly": True,
                 "secure": False, "sameSite": "Lax"}]}))
        cls.files = []
        cls.addClassCleanup(lambda: [f.unlink(missing_ok=True) for f in cls.files])
        for name, text in SPECS.items():
            cls.add(name, text)
        cls.result = cls.play("zz-selftest-", E2E_REPORT=str(cls.tmp / "report.json"))
        cls.kept = [str(p) for p in (cls.web / "test-results/journeys").rglob("*") if "selftest" in str(p)]   # the next run empties it
        cls.tests = {}
        for suite in json.loads((cls.tmp / "report.json").read_text())["suites"]:
            for spec in suite["specs"]:
                run = spec["tests"][0]["results"][-1]
                cls.tests[spec["title"]] = (run["status"], re.sub(r"\x1b\[[0-9;]*m", "", json.dumps(run["errors"])))

    @classmethod
    def add(cls, name, text):
        f = cls.web / "e2e/journeys" / ("zz-selftest-%s.spec.ts" % name)
        cls.files.append(f)
        f.write_text(text)

    @classmethod
    def play(cls, pattern, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("E2E_") and k != "CI"}
        base.update({"E2E_BASE_URL": "http://127.0.0.1:%d" % cls.server.server_address[1], "E2E_SESSION_DIR": str(cls.tmp)})
        base.update(env)
        return subprocess.run(["node_modules/.bin/playwright", "test", "-c", "playwright.journeys.config.ts", pattern],
                              cwd=cls.web, env={k: v for k, v in base.items() if v is not None}, capture_output=True, text=True)

    def failed(self, name, needle):
        status, errors = self.tests[name]
        self.assertEqual(status, "failed", name)
        self.assertIn(needle, errors)

    def passed(self, name):
        self.assertEqual(self.tests[name][0], "passed", self.tests[name][1])

    def test_a_clean_page_passes(self):
        self.passed("clean")

    def test_a_console_error_fails_unless_it_is_allowed(self):
        self.failed("console", "boom one")
        self.passed("allowed")
        self.failed("allowed-other", "boom one")

    def test_an_error_in_the_page_or_in_a_window_it_opens_fails(self):
        self.failed("throws", "boom two")
        self.failed("popup", "boom one")
        self.failed("session-console", "boom one")

    def test_an_accessibility_problem_fails(self):
        self.failed("noalt", "image-alt")

    def test_a_journey_that_never_looks_fails(self):
        self.failed("nolook", "never called look")
        self.failed("empty", "never called look")

    def test_each_user_has_an_own_saved_session(self):
        self.passed("session")

    def test_a_missing_session_says_what_to_run(self):
        self.failed("nosession", "no session for user_z: run scripts/journeys.sh")

    def test_a_failed_journey_keeps_its_trace_and_every_state_its_screenshot(self):
        kept = self.kept
        self.assertTrue([p for p in kept if "session-console" in p and p.endswith("trace.zip")], kept)
        self.assertTrue([p for p in kept if "session-console" in p and p.endswith("me.png")], kept)
        self.assertTrue([p for p in kept if "clean" in p and p.endswith("ok.png")], kept)
        self.assertFalse([p for p in kept if "clean" in p and p.endswith("trace.zip")], kept)

    def test_a_skipped_journey_is_reported_as_skipped(self):
        self.add("skip", SPECS["clean"].replace("test('clean'", "test.skip('skip'"))
        r = self.play("zz-selftest-skip", E2E_REPORT=str(self.tmp / "skip.json"))
        self.files.pop().unlink()
        self.assertEqual(r.returncode, 0, r.stdout)   # so scripts/journeys.sh has to read the report
        self.assertEqual(json.loads((self.tmp / "skip.json").read_text())["stats"]["skipped"], 1)

    def test_a_journey_that_fails_before_it_looks_keeps_a_screenshot(self):
        self.assertTrue([p for p in self.kept if "session-early" in p and p.endswith(".png")], self.kept)

    def test_the_product_is_only_looked_for_on_this_computer(self):
        """An IPv6 listener or a proxy must not get the sign-in."""
        port = self.server.server_address[1]
        r = self.play("zz-selftest-clean", E2E_BASE_URL="http://app.localtest.me:%d" % port, http_proxy="http://127.0.0.1:9",
                      HTTP_PROXY="http://127.0.0.1:9")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_request_outside_the_page_stays_on_ipv4(self):
        """page.request and request run in Node, which does not know the browser's rules: another program on [::1] must not
        get the session."""
        found = subprocess.run(["node", "-e", "require('dns').lookup('app.localtest.me',{all:true},(e,a)=>console.log(JSON.stringify(a||[])))"],
                               capture_output=True, text=True).stdout
        if '"::1"' not in found:
            self.skipTest("app.localtest.me has no IPv6 address here (a Mac says so): nothing to prove")
        port, hits = self.server.server_address[1], []

        class Other(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"other")

            def log_message(self, *a):
                pass

        class V6(http.server.ThreadingHTTPServer):
            address_family = socket.AF_INET6

        try:
            other = V6(("::1", port), Other)
        except OSError as e:
            self.skipTest("no IPv6 here: %s" % e)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        self.add("outside", HEAD + "test('outside', async ({ page, request, look }) => {\n" + OK +
                 "  for (const from of [page.request, request])\n"
                 "    expect(await (await from.get('/ok')).text()).toContain('fine')\n})\n")
        r = self.play("zz-selftest-outside", E2E_BASE_URL="http://app.localtest.me:%d" % port)
        self.files.pop().unlink()
        self.assertEqual((r.returncode, hits), (0, []), r.stdout)

    def test_it_never_runs_with_the_passwords_or_without_an_address(self):
        for env, needle in (({"E2E_USERS_FILE": "/x"}, "E2E_USERS_FILE"), ({"E2E_SESSION_DIR": None}, "E2E_SESSION_DIR"),
                            ({"E2E_BASE_URL": None}, "E2E_BASE_URL")):
            r = self.play("zz-selftest-clean", **env)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(needle, r.stdout + r.stderr)

    def test_a_journey_marked_only_is_refused(self):
        self.add("only", SPECS["clean"].replace("test('clean'", "test.only('only'"))
        r = self.play("zz-selftest-only")
        self.files.pop().unlink()
        self.assertNotEqual(r.returncode, 0)


STUB = r"""#!/usr/bin/env python3
import base64, json, os, pathlib, signal, sys, time
name, args, d = pathlib.Path(sys.argv[0]).name, sys.argv[1:], pathlib.Path(sys.argv[0]).resolve().parent.parent
cfg = json.loads((d / "cfg.json").read_text())
line = " ".join([name] + args)
if name == "npx" and args[:1] == ["--yes"]:
    args = args[2:]
env = os.environ
sessions = env.get("E2E_SESSION_DIR")
with open(d / "log", "a") as f:
    f.write(json.dumps({"line": line, "users": env.get("E2E_USERS_FILE"), "sessions": sessions, "debug": env.get("DEBUG"),
                        "remote": sorted(k for k in env if k.startswith(("PW_TEST_CONNECT", "SELENIUM"))),
                        "url": env.get("E2E_BASE_URL"), "mode": oct(os.stat(sessions).st_mode & 0o777) if sessions else None,
                        "files": sorted(os.listdir(sessions)) if sessions else None}) + "\n")
if name == "kubectl":
    if args[:2] == ["config", "current-context"]: print(cfg.get("context", "kind-pavedline-ci"))
    elif "nodes" in args: print(cfg.get("nodes", "node/pavedline-ci-control-plane"))
    elif "secret" in args: print(base64.b64encode(cfg.get("secret", '[{"password": "MARKER-pw"}]').encode()).decode(), end=""); sys.exit(cfg.get("secret_rc", 0))
    sys.exit(0)
if name == "docker":
    print(cfg.get("port", "127.0.0.1:8080")); sys.exit(0)
if args == ["--version"]:
    print(cfg.get("pnpm", "11.28.8")); sys.exit(0)
for step in ("install --frozen-lockfile", "playwright install", "playwright.signin.config.ts", "playwright.journeys.config.ts"):
    if step in line:
        if step == "playwright.signin.config.ts":
            assert "MARKER-pw" in open(env["E2E_USERS_FILE"]).read()
            open(os.path.join(sessions, "test_a_member.json"), "w").write("{}")
            if cfg.get("hang"):
                (d / "hanging").write_text("x"); signal.signal(signal.SIGINT, lambda *a: sys.exit(130)); time.sleep(20)
        if step == "playwright.journeys.config.ts" and "report" in cfg:
            open(env["E2E_REPORT"], "w").write(json.dumps(cfg["report"]))
        sys.exit(cfg.get(step, 0))
sys.exit(99)
"""


def report(**files):
    """A Playwright JSON report: file name -> the status of its one test."""
    return {"suites": [{"file": f + ".spec.ts", "specs": [], "suites": [{"specs": [
        {"file": f + ".spec.ts", "ok": s in ("expected", "skipped"), "tests": [{"status": s}]}]}]} for f, s in files.items()]}


class Script(unittest.TestCase):
    """scripts/journeys.sh with stand-ins for kubectl, docker, node and pnpm."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.product, self.bin, self.temp = self.tmp / "product", self.tmp / "bin", self.tmp / "temp"
        (self.product / "scripts").mkdir(parents=True)
        (self.product / "apps/web/e2e/journeys").mkdir(parents=True)
        (self.product / "package.json").write_text('{"packageManager": "pnpm@11.28.8+sha512.abc"}')
        self.bin.mkdir()
        self.temp.mkdir()
        shutil.copy(PACK / "files/scripts/journeys.sh", self.product / "scripts/journeys.sh")
        for n in ("kubectl", "docker", "node", "pnpm", "npx"):
            (self.bin / n).write_text(STUB)
            (self.bin / n).chmod(0o755)
        for n in ("bash", "sh", "env", "python3", "dirname", "mktemp", "mkdir", "rm", "grep", "find", "sed", "head", "cat"):
            (self.bin / n).symlink_to(shutil.which(n))   # nothing else of this computer is on PATH
        self.cfg()
        self.journeys("AT-001-see-items", "companies")

    def journeys(self, *names):
        for n in names:
            (self.product / "apps/web/e2e/journeys" / (n + ".spec.ts")).write_text(HEAD)

    def cfg(self, **values):
        values.setdefault("report", report(**{"AT-001-see-items": "expected", "companies": "expected"}))
        (self.tmp / "cfg.json").write_text(json.dumps({k: v for k, v in values.items() if v is not None}))

    def start(self, *args, **env):
        return subprocess.Popen([str(self.bin / "bash"), str(self.product / "scripts/journeys.sh"), *args], text=True,
                                env={"PATH": str(self.bin), "TMPDIR": str(self.temp), "HOME": str(self.tmp), **env},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)

    def run_(self, *args, rc=0, **env):
        (self.tmp / "log").write_text("")
        p = self.start(*args, **env)
        out = p.communicate(timeout=30)[0]
        self.assertEqual(p.returncode, rc, out)
        self.assertNotIn("MARKER-pw", out)
        self.assertEqual(os.listdir(self.temp), [], "the private folder is left behind")
        self.calls = [json.loads(x) for x in (self.tmp / "log").read_text().splitlines()]
        return out.rstrip().splitlines()[-1]

    def step(self, needle):
        found = [c for c in self.calls if needle in c["line"]]
        self.assertEqual(len(found), 1, needle)
        return found[0]

    def ran(self, needle):
        return [c for c in self.calls if needle in c["line"]]

    def test_it_signs_in_then_runs_the_journeys_without_a_password(self):
        self.assertEqual(self.run_("ci"), "journeys passed: 2")
        order = [c["line"] for c in self.calls if c["line"].startswith("pnpm ") and "--version" not in c["line"]]
        self.assertEqual([next(n for n in ("--frozen-lockfile", "install chromium", "signin", "journeys") if n in x) for x in order],
                         ["--frozen-lockfile", "install chromium", "signin", "journeys"])
        first, second = self.step("playwright.signin.config.ts"), self.step("playwright.journeys.config.ts")
        self.assertEqual(first["mode"], "0o700")
        self.assertEqual(first["sessions"], second["sessions"])
        self.assertEqual(first["url"], "http://app.localtest.me:8080")
        self.assertTrue(first["users"])
        self.assertIsNone(second["users"])
        self.assertEqual(second["files"], ["test_a_member.json"])   # and no file with passwords
        self.assertFalse([c for c in self.calls if "MARKER-pw" in c["line"]])

    def test_playwright_never_logs_what_it_types(self):
        self.run_("ci", DEBUG="pw:protocol", E2E_USERS_FILE="/elsewhere")
        self.assertIsNone(self.step("playwright.signin.config.ts")["debug"])
        self.assertIsNone(self.step("playwright.journeys.config.ts")["users"])

    def test_a_remote_browser_is_never_used(self):
        """With one of these set, Playwright would type the passwords into a browser on another computer."""
        self.run_("ci", PW_TEST_CONNECT_WS_ENDPOINT="ws://elsewhere", PW_TEST_CONNECT_HEADERS="{}",
                  PW_TEST_CONNECT_EXPOSE_NETWORK="*", SELENIUM_REMOTE_URL="http://elsewhere")
        for config in ("playwright.signin.config.ts", "playwright.journeys.config.ts"):
            self.assertEqual(self.step(config)["remote"], [], config)

    def test_a_name_that_leads_elsewhere_stops_it(self):
        """The browser is told where *.localtest.me is; a request outside the page asks the system."""
        fake = self.tmp / "dns"
        fake.mkdir()
        (fake / "sitecustomize.py").write_text(
            "import socket\nsocket.getaddrinfo = lambda h, *a, **k: [(2, 1, 6, '', ('203.0.113.7', 0))]\n")
        self.assertIn("not this computer", self.run_("ci", rc=1, PYTHONPATH=str(fake)))
        self.assertFalse(self.ran("secret"))
        self.assertFalse(self.ran("playwright.signin.config.ts"))
        (fake / "sitecustomize.py").write_text(
            "import socket\ndef no(*a, **k): raise socket.gaierror('offline')\nsocket.getaddrinfo = no\n")
        self.assertEqual(self.run_("ci", PYTHONPATH=str(fake)), "journeys passed: 2")   # offline is fine

    def test_refused_before_any_other_command(self):
        for cfg, calls in (({"context": "prod"}, 1), ({"nodes": "node/other"}, 2)):
            self.cfg(**cfg)
            self.assertIn("refusing", self.run_("ci", rc=2))
            self.assertEqual(len(self.calls), calls)

    def test_another_product_on_the_port_is_refused(self):
        self.cfg(port="127.0.0.1:18080")
        self.assertIn("port 8080", self.run_("ci", rc=2))
        self.assertFalse(self.ran("secret"))
        # The app and Logto answer on 8080 only: another port that is ours says nothing about who gets the passwords.
        self.assertIn("port 8080", self.run_("ci", rc=2, PAVEDLINE_GATEWAY_PORT="18080"))
        self.assertFalse(self.ran("secret"))

    def test_the_passwords_are_read_after_the_installs(self):
        self.run_("ci")
        lines = [c["line"] for c in self.calls]
        self.assertGreater(next(i for i, x in enumerate(lines) if "secret" in x),
                           next(i for i, x in enumerate(lines) if "playwright install" in x))

    def test_a_test_that_would_not_run_is_refused(self):
        folder = self.product / "apps/web/e2e/journeys"
        (folder / "sub").mkdir()
        for name in ("AT-002-x.test.ts", "AT-002-x.spec.tsx", "sub/AT-002-x.spec.ts", "AT-002-x.spec.js"):
            (folder / name).write_text(HEAD)
            last = self.run_("ci", rc=1)
            self.assertRegex(last, "^journeys FAILED: .*" + re.escape(name))
            self.assertFalse(self.ran("secret"))
            (folder / name).unlink()

    def test_a_journey_without_the_helper_is_refused(self):
        self.journeys("AT-002-x")
        (self.product / "apps/web/e2e/journeys/AT-002-x.spec.ts").write_text("import { test } from '@playwright/test'\n")
        self.assertRegex(self.run_("ci", rc=1), r"^journeys FAILED: .*AT-002-x\.spec\.ts.*journey")
        self.assertFalse(self.ran("secret"))

    def test_a_journey_with_the_plain_playwright_test_is_refused(self):
        f = self.product / "apps/web/e2e/journeys/companies.spec.ts"
        f.write_text("import { test } from '@playwright/test'\nimport { expect } from './journey'\n")
        self.assertRegex(self.run_("ci", rc=1), r"^journeys FAILED: companies\.spec\.ts.*journey")
        self.assertFalse(self.ran("secret"))
        f.write_text("import type { Page } from '@playwright/test'\n" + HEAD)
        self.assertEqual(self.run_("ci"), "journeys passed: 2")

    def test_the_files_of_an_editor_do_not_matter(self):
        for name in (".AT-001-see-items.spec.ts.swp", "AT-001-see-items.spec.ts.orig", "companies.spec.ts~"):
            (self.product / "apps/web/e2e/journeys" / name).write_text("")
        self.assertEqual(self.run_("ci"), "journeys passed: 2")

    def test_a_journey_that_is_expected_to_fail_is_a_failure(self):
        r = report(**{"AT-001-see-items": "expected", "companies": "expected"})
        r["suites"][0]["suites"][0]["specs"][0]["tests"][0]["expectedStatus"] = "failed"
        self.cfg(report=r)
        self.assertRegex(self.run_("ci", rc=1), r"^journeys FAILED: AT-001-see-items\.spec\.ts ")

    def test_a_space_in_a_file_name(self):
        self.journeys("AT-002-see all")
        self.cfg(report=report(**{"AT-001-see-items": "expected", "companies": "expected", "AT-002-see all": "expected"}))
        self.assertEqual(self.run_("ci"), "journeys passed: 3")

    def test_usage(self):
        for args in ((), ("ci", "x"), ("Bad_Name",), ("ci", "--only"), ("ci", "--only", "AT-1"), ("ci", "--only", "../x"), ("ci", "--nope")):
            self.run_(*args, rc=2)
            self.assertEqual(self.calls, [])

    def test_only_one_journey(self):
        self.cfg(report=report(**{"AT-001-see-items": "expected"}))
        self.assertEqual(self.run_("ci", "--only", "AT-001"), "journeys passed: 1")
        self.assertIn("journeys/AT-001-", self.step("playwright.journeys.config.ts")["line"])
        self.step("playwright.signin.config.ts")
        self.cfg(report=report(**{"companies": "expected"}))
        self.journeys("AT-0011-other")
        self.run_("ci", "--only", "companies")
        self.assertIn("journeys/companies.", self.step("playwright.journeys.config.ts")["line"])
        self.assertIn("AT-002", self.run_("ci", "--only", "AT-002", rc=1))
        self.assertFalse(self.ran("playwright"))

    def test_a_failed_journey_is_named_with_its_folder(self):
        self.cfg(**{"playwright.journeys.config.ts": 1, "report": report(**{"AT-001-see-items": "unexpected", "companies": "expected"})})
        last = self.run_("ci", rc=1)
        self.assertRegex(last, r"^journeys FAILED: AT-001-see-items\.spec\.ts ")
        self.assertNotIn("companies", last)
        self.assertIn("apps/web/test-results/journeys", last)

    def test_a_skipped_a_missing_or_an_unreadable_result_is_a_failure(self):
        for cfg, needle in (({"report": report(**{"AT-001-see-items": "skipped", "companies": "expected"})}, "AT-001-see-items"),
                            ({"report": report()}, "no journey ran"),
                            ({"report": report(**{"companies": "expected"})}, "AT-001-see-items"),
                            ({"report": report(**{"AT-001-see-items": "expected", "companies": "expected"}),
                              "playwright.journeys.config.ts": 1}, "journeys FAILED"),
                            ({"report": {}}, "no journey ran")):
            self.cfg(**cfg)
            last = self.run_("ci", rc=1)
            self.assertIn("journeys FAILED", last)
            self.assertIn(needle, last)
        (self.tmp / "cfg.json").write_text("{}")   # no report at all
        self.assertIn("journeys FAILED", self.run_("ci", rc=1))

    def test_a_failed_sign_in_stops_before_the_journeys(self):
        self.cfg(**{"playwright.signin.config.ts": 1})
        self.assertRegex(self.run_("ci", rc=1), "^journeys FAILED: .*sign")
        self.assertFalse(self.ran("playwright.journeys.config.ts"))

    def test_no_journeys_yet(self):
        for f in (self.product / "apps/web/e2e/journeys").iterdir():
            f.unlink()
        self.assertEqual(self.run_("ci"), "journeys: sign-in only, no journeys written yet")
        self.assertFalse(self.ran("playwright.journeys.config.ts"))

    def test_what_is_missing_is_named(self):
        self.cfg(secret_rc=1)
        self.assertRegex(self.run_("ci", rc=1), "^journeys FAILED: .*test-users")
        self.cfg(secret="[]")
        self.assertRegex(self.run_("ci", rc=1), "^journeys FAILED: .*test-users")
        for step, needle in (("install --frozen-lockfile", "packages"), ("playwright install", "Chromium")):
            self.cfg(**{step: 1})
            self.assertRegex(self.run_("ci", rc=1), "^journeys FAILED: .*" + needle)
        self.cfg()
        (self.bin / "node").unlink()
        self.assertRegex(self.run_("ci", rc=1), r"^journeys FAILED: Node\.js")

    def test_the_pinned_pnpm_is_fetched_when_another_one_is_installed(self):
        self.cfg(pnpm="9.0.0")
        self.run_("ci")
        self.assertTrue(self.step("playwright.signin.config.ts")["line"].startswith("npx --yes pnpm@11.28.8 "))
        (self.bin / "pnpm").unlink()
        self.run_("ci")

    def test_system_packages_for_the_browser_only_on_request(self):
        self.run_("ci")
        self.assertNotIn("--with-deps", self.step("playwright install")["line"])
        self.run_("ci", PAVEDLINE_PLAYWRIGHT_DEPS="1")
        self.assertIn("--with-deps", self.step("playwright install")["line"])

    def test_ctrl_c_leaves_nothing_behind(self):
        self.cfg(hang=True)
        p = self.start("ci")
        for _ in range(100):
            if (self.tmp / "hanging").exists():
                break
            time.sleep(0.1)
        self.assertTrue(os.listdir(self.temp))
        os.killpg(p.pid, signal.SIGINT)
        out = p.communicate(timeout=20)[0]
        self.assertEqual(p.returncode, 130, out)
        self.assertEqual(os.listdir(self.temp), [])


class Files(unittest.TestCase):
    def test_no_retries_a_time_limit_and_no_passwords(self):
        t = (WEB / "playwright.journeys.config.ts").read_text()
        for needle in ("retries: 0", "globalTimeout: 600_000", "workers: 2", "'retain-on-failure'", "E2E_USERS_FILE",
                       "testDir: './e2e/journeys'"):
            self.assertIn(needle, t)

    def test_both_runs_go_to_this_computer_and_keep_their_files_apart(self):
        for name, out in (("signin", "./test-results/signin"), ("journeys", "./test-results/journeys")):
            t = (WEB / ("playwright.%s.config.ts" % name)).read_text()
            self.assertIn("--host-resolver-rules=MAP *.localtest.me 127.0.0.1", t)
            self.assertIn("'--proxy-server=direct://'", t)   # on Linux --no-proxy-server does not win over http_proxy
            self.assertIn("outputDir: '%s'" % out, t)
            self.assertIn("\nsetDefaultResultOrder('ipv4first')\n", t)
            for name in ("PW_TEST_CONNECT_WS_ENDPOINT", "SELENIUM_REMOTE_URL"):   # also when someone runs the config by hand
                self.assertIn("'%s'" % name, t)
            self.assertIn("delete process.env[name]", t)

    def test_the_other_browser_tests_leave_the_journeys_alone(self):
        self.assertIn("'**/journeys/**'", (WEB / "playwright.config.ts").read_text())

    def test_the_script_can_run_and_signing_in_has_a_time_limit(self):
        self.assertTrue(os.access(PACK / "files/scripts/journeys.sh", os.X_OK))
        self.assertIn("globalTimeout: 300_000", (WEB / "playwright.signin.config.ts").read_text())

    def test_the_starter_check_runs_the_helper(self):
        t = (ROOT / "scripts/starter_check.sh").read_text()
        self.assertIn('JOURNEYS_WEB_APP="$T/apps/web" python3 -m unittest tests.test_journeys.Helper', t)
        self.assertIn("step unit-journeys-helper", t)


if __name__ == "__main__":
    unittest.main()
