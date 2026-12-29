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
import subprocess
import tempfile
import threading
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
        kept = [str(p) for p in (self.web / "test-results/journeys").rglob("*") if "selftest" in str(p)]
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


class Files(unittest.TestCase):
    def test_no_retries_a_time_limit_and_no_passwords(self):
        t = (WEB / "playwright.journeys.config.ts").read_text()
        for needle in ("retries: 0", "globalTimeout: 600_000", "workers: 2", "'retain-on-failure'", "E2E_USERS_FILE",
                       "testDir: './e2e/journeys'"):
            self.assertIn(needle, t)

    def test_the_other_browser_tests_leave_the_journeys_alone(self):
        self.assertIn("'**/journeys/**'", (WEB / "playwright.config.ts").read_text())

    def test_the_starter_check_runs_the_helper(self):
        t = (ROOT / "scripts/starter_check.sh").read_text()
        self.assertIn('JOURNEYS_WEB_APP="$T/apps/web" python3 -m unittest tests.test_journeys.Helper', t)
        self.assertIn("step unit-journeys-helper", t)


if __name__ == "__main__":
    unittest.main()
