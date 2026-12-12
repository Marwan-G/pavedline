"""The blueprint: a local page that shows what will be built and takes the step-0 answers."""
import contextlib
import http.client
import io
import json
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "pavedline"
HERE = PLUGIN / "scripts" / "blueprint"
sys.path.insert(0, str(HERE))
import blueprint  # noqa: E402
import diagram  # noqa: E402

GOOD = {"action": "approve", "name": "late-invoices", "product": "Chases late invoices for small shops.",
        "answers": {"tenancy": "business"}, "custom": {}, "notes": {}, "compliance": {}}


def payload(**kw):
    p = {**json.loads(json.dumps(GOOD)), **kw}
    if isinstance(p["answers"], dict):
        p["answers"] = {"tenancy": "business", **p["answers"]}
    return p


def values(env):
    return (PLUGIN / "stacks/nextjs-fastapi/files/infra/k8s/apps/postgres" / ("values%s.yaml" % env)).read_text()


class Catalog(unittest.TestCase):
    def setUp(self):
        self.cat = blueprint.load_catalog()

    def test_only_tenancy_has_no_default(self):
        # architecture-intake defines none: it is hard to undo, so a click on Approve must not decide it
        self.assertEqual([c["id"] for c in self.cat["choices"] if c["default"] is None], ["tenancy"])
        self.assertIn("There is no default", (PLUGIN / "skills/architecture-intake/SKILL.md").read_text())

    def test_numbers_in_the_pictures_match_the_charts(self):
        sub = {(v, n["id"]): n["sub"] for v, x in self.cat["views"].items() for n in x["nodes"]}
        for view, env in (("local", "-local"), ("cloud", "-staging"), ("cloud", "-production")):
            n = re.search(r"^  instances: (\d+)", values(env), re.M).group(1)
            self.assertRegex(sub[(view, "postgres")], r"\b%s cop(y|ies)\b" % n)
        days = re.search(r"retention: (\d+)d", values("")).group(1)
        self.assertIn("every day, kept %s days" % days, sub[("cloud", "backups")])
        self.assertRegex(values(""), r'schedule: "0 0 \d+ \* \* \*"')
        self.assertIn("localhost:8080", sub[("local", "browser")])
        self.assertIn("8080", (PLUGIN / "scripts/local-cluster/kind-config.yaml.tpl").read_text())

    def test_every_choice_has_one_recommended_default(self):
        for c in self.cat["choices"]:
            if c["default"] is None:
                continue
            ids = [o["id"] for o in c["options"]]
            self.assertEqual(len(ids), len(set(ids)), c["id"])
            want = c["default"] if isinstance(c["default"], list) else [c["default"]]
            for d in want:
                self.assertIn(d, ids, c["id"])
            for o in c["options"]:
                self.assertTrue(o["changes"].strip(), "%s/%s says what it changes" % (c["id"], o["id"]))

    def test_choices_point_at_nodes_that_exist(self):
        nodes = {n["id"] for v in self.cat["views"].values() for n in v["nodes"]}
        for c in self.cat["choices"]:
            for n in c.get("nodes", []):
                self.assertIn(n, nodes, c["id"])

    def test_step_zero_questions_are_all_there(self):
        by_q = {c.get("question") for c in self.cat["choices"]}
        self.assertTrue({"2", "2.1", "3", "4", "5", "6", "7"} <= by_q)
        comp = next(c for c in self.cat["choices"] if c["question"] == "3")
        self.assertIn(comp["ask"], (PLUGIN / "skills/compliance/SKILL.md").read_text())

    def test_cloud_provider_is_never_a_choice(self):
        self.assertNotRegex(json.dumps(self.cat["choices"]), r"(?i)\b(aws|azure|gcp|google cloud|oracle)\b")

    def test_every_node_says_what_it_is_and_when_it_arrives(self):
        for name, v in self.cat["views"].items():
            for n in v["nodes"]:
                for k in ("id", "title", "sub", "what", "why", "arrives"):
                    self.assertTrue(n.get(k), "%s/%s: %s" % (name, n.get("id"), k))

    def test_versions_are_not_repeated_here(self):
        # versions.env is the one home of the pins
        self.assertNotRegex(json.dumps(self.cat), r"\bv?\d+\.\d+\.\d+\b")


class Diagram(unittest.TestCase):
    def setUp(self):
        self.cat = blueprint.load_catalog()

    def test_svg_is_valid_and_has_every_node(self):
        for view, v in self.cat["views"].items():
            svg = diagram.render(view, self.cat)
            root = ET.fromstring(svg)
            ids = {e.get("data-node") for e in root.iter() if e.get("data-node")}
            self.assertEqual(ids, {n["id"] for n in v["nodes"]})

    def test_nodes_do_not_overlap_and_stay_on_the_board(self):
        for view, v in self.cat["views"].items():
            boxes = [(n["id"], n["x"], n["y"], n.get("w", diagram.W), n.get("h", diagram.H)) for n in v["nodes"]]
            for i, (a, ax, ay, aw, ah) in enumerate(boxes):
                self.assertTrue(0 <= ax and ax + aw <= v["width"] and 0 <= ay and ay + ah <= v["height"], a)
                for b, bx, by, bw, bh in boxes[i + 1:]:
                    self.assertFalse(ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah, (view, a, b))

    def test_readme_pictures_are_current(self):
        for view in self.cat["views"]:
            committed = (ROOT / "docs" / ("blueprint-%s.svg" % view)).read_text()
            self.assertEqual(committed, diagram.render(view, self.cat),
                             "run: python3 plugins/pavedline/scripts/blueprint/blueprint.py --svg docs")


class Answers(unittest.TestCase):
    def setUp(self):
        self.cat = blueprint.load_catalog()

    def check(self, p):
        return blueprint.validate(p, self.cat)

    def test_who_uses_it_must_be_answered(self):
        p = payload()
        p["answers"] = {}
        self.assertIn("Please choose one answer", " ".join(self.check(p)[1]))

    def test_notes_belong_to_one_picture(self):
        rec, errors = self.check(payload(notes={"cloud/mail": "Which vault?"}))
        self.assertEqual(errors, [])
        out = blueprint.summary(rec, self.cat)
        self.assertIn("OPINION on In the cloud, Secrets vault: Which vault?", out)
        self.assertNotIn("Pretend email", out)
        self.assertTrue(self.check(payload(notes={"mail": "x"}))[1])

    def test_the_runtime_already_here_is_recommended(self):
        for have, want in (({"colima", "docker"}, None), ({"orb", "docker"}, "orbstack"), ({"docker"}, "docker-desktop"), (set(), None)):
            self.assertEqual(blueprint.found_runtime(lambda t, h=have: t if t in h else None), want, have)

    def test_empty_answers_mean_the_recommended_defaults(self):
        rec, errors = self.check(payload())
        self.assertEqual(errors, [])
        self.assertEqual(rec["answers"]["tenancy"], "business")
        self.assertEqual(rec["answers"]["surfaces"], ["web", "site", "mobile", "api"])
        self.assertEqual(rec["changed"], [])
        self.assertEqual(rec["pace"], "essentials")

    def test_a_changed_answer_is_listed(self):
        rec, errors = self.check(payload(answers={"mode": "team", "surfaces": ["web"]}))
        self.assertEqual(errors, [])
        self.assertEqual(rec["changed"], ["mode", "surfaces"])
        self.assertIn("api", rec["answers"]["surfaces"], "the API always counts")

    def test_bad_input_is_refused(self):
        for bad in (payload(product="  "), payload(answers={"tenancy": "nope"}), payload(answers={"nope": "x"}),
                    payload(name="Bad Name!"), payload(notes={"nope": "x"}), payload(answers=[]),
                    payload(product="x" * 5000), payload(answers={"surfaces": "web"}), payload(notes={"local/api": 3}),
                    payload(answers={"backend": "other"}), payload(compliance={"x": "y"}), [], "x", None):
            _, errors = self.check(bad)
            self.assertTrue(errors, repr(bad)[:80])

    def test_other_needs_its_own_words(self):
        rec, errors = self.check(payload(answers={"backend": "other"}, custom={"backend": "Django"}))
        self.assertEqual(errors, [])
        self.assertEqual(rec["custom"], {"backend": "Django"})

    def test_single_tenant_drops_the_isolation_model(self):
        rec, errors = self.check(payload(answers={"tenancy": "single"}))
        self.assertEqual(errors, [])
        self.assertNotIn("isolation", rec["answers"])


class CanOpen(unittest.TestCase):
    def test_reasons(self):
        ok = {"DISPLAY": ":0"}
        self.assertTrue(blueprint.can_open(ok, "linux")[0])
        self.assertTrue(blueprint.can_open({}, "darwin")[0])
        for env, plat in (({}, "linux"), ({"CI": "true"}, "darwin"), ({"SSH_CONNECTION": "x"}, "darwin"),
                          ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, "darwin"), ({"CLAUDE_CODE_REMOTE": "true"}, "linux")):
            opened, why = blueprint.can_open(env, plat)
            self.assertFalse(opened, (env, plat))
            self.assertTrue(why)


class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.out = self.root / "docs/business/BLUEPRINT.json"
        self.srv = blueprint.make_server(self.out, blueprint.load_catalog(), {})
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def req(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % self.port}
        h.update({k.replace("_", "-"): v for k, v in headers.items()})
        c.request(method, path, body=body, headers={k: v for k, v in h.items() if v is not None})
        r = c.getresponse()
        data = r.read().decode()
        c.close()
        return r, data

    def test_listens_on_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_page_needs_the_token_and_loads_nothing_from_outside(self):
        self.assertEqual(self.req("GET", "/")[0].status, 404)
        r, html = self.req("GET", "/%s/" % self.srv.token)
        self.assertEqual(r.status, 200)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        self.assertNotRegex(html, r"""(?:src|href)=["']https?://""")
        self.assertNotIn("@import", html)

    def test_other_hosts_and_origins_are_refused(self):
        path = "/%s/submit" % self.srv.token
        self.assertEqual(self.req("GET", "/%s/" % self.srv.token, Host="evil.example")[0].status, 403)
        self.assertEqual(self.req("POST", path, json.dumps(GOOD), Origin="https://evil.example")[0].status, 403)
        self.assertEqual(self.req("POST", path, json.dumps(GOOD), Origin=None)[0].status, 403)
        self.assertEqual(self.req("POST", "/wrong/submit", json.dumps(GOOD))[0].status, 404)
        self.assertFalse(self.out.exists())

    def test_bad_bodies_write_nothing(self):
        path = "/%s/submit" % self.srv.token
        self.assertEqual(self.req("POST", path, "{not json")[0].status, 400)
        self.assertEqual(self.req("POST", path, "x" * (blueprint.MAX_BODY + 1))[0].status, 413)
        r, data = self.req("POST", path, json.dumps(payload(product="")))
        self.assertEqual(r.status, 400)
        self.assertTrue(json.loads(data)["errors"])
        self.assertFalse(self.out.exists())

    def test_approve_writes_the_record(self):
        r, _ = self.req("POST", "/%s/submit" % self.srv.token, json.dumps(payload(notes={"local/argocd": "Why not Flux?"})))
        self.assertEqual(r.status, 200)
        rec = json.loads(self.out.read_text())
        self.assertEqual(rec["notes"], {"local/argocd": "Why not Flux?"})
        self.assertEqual(self.srv.outcome, "approved")
        self.assertRegex(rec["approved_at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_ask_in_chat_writes_nothing(self):
        r, _ = self.req("POST", "/%s/submit" % self.srv.token, json.dumps({"action": "chat"}))
        self.assertEqual(r.status, 200)
        self.assertEqual(self.srv.outcome, "chat")
        self.assertFalse(self.out.exists())

    def test_a_closed_tab_still_counts_and_only_the_first_answer_wins(self):
        body = json.dumps(GOOD).encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            s.sendall(("POST /%s/submit HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nOrigin: http://127.0.0.1:%d\r\n"
                       "Content-Length: %d\r\n\r\n" % (self.srv.token, self.port, self.port, len(body))).encode() + body)
            self.assertTrue(self.srv.done.wait(5))
        self.assertEqual(self.srv.outcome, "approved")
        self.assertEqual(self.srv.record["name"], "late-invoices")
        self.assertEqual(self.req("POST", "/%s/submit" % self.srv.token, json.dumps({"action": "chat"}))[0].status, 409)
        self.assertEqual(self.srv.outcome, "approved")

    def test_a_lost_reply_does_not_hang_the_caller(self):
        with mock.patch.object(blueprint.Handler, "_json", side_effect=BrokenPipeError):
            with self.assertRaises((http.client.HTTPException, OSError)):
                self.req("POST", "/%s/submit" % self.srv.token, json.dumps(GOOD))
        self.assertTrue(self.srv.done.wait(5))
        self.assertIsNotNone(self.srv.record)

    def test_odd_content_length_is_refused(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(("POST /%s/submit HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nOrigin: http://127.0.0.1:%d\r\nContent-Length: "
                       % (self.srv.token, self.port, self.port)).encode() + b"\xb2\r\n\r\n")
            self.assertIn(b" 411 ", s.recv(200))

    def test_prefill_cannot_break_out_of_the_page(self):
        html = blueprint.build_page(blueprint.load_catalog(), {"product": "</script><script>alert(1)</script>"}, "t", {})
        self.assertNotIn("</script><script>alert(1)", html)


class Page(unittest.TestCase):
    """The page is the whole of step 0, so its script runs here against a minimal document."""

    def script(self, prefill):
        html = blueprint.build_page(blueprint.load_catalog(), prefill, "t", {"git": True})
        return re.search(r"<script>(.*)</script>", html, re.S).group(1)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_script_parses(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "page.js"
            f.write_text(self.script({}))
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_every_id_the_script_uses_is_in_the_page(self):
        html = (HERE / "page.html").read_text()
        markup, script = html.split("<script>")
        made = {"note"}  # created by the script
        for i in set(re.findall(r'\$\("([a-z-]+)"\)', script)) - made - {"c-"}:
            if not i.startswith("c-"):
                self.assertIn('id="%s"' % i, markup, i)

    def test_the_page_sends_what_the_server_reads(self):
        script = (HERE / "page.html").read_text().split("<script>")[1]
        sent = re.search(r'act\(\{action: "approve", (.*?)\}\,\n', script, re.S).group(1)
        for key in ("name", "product", "answers", "custom", "notes", "compliance"):
            self.assertRegex(sent, r"\b%s\b" % key)
        for key in blueprint.COMPLIANCE_KEYS:
            self.assertIn('"%s"' % key, script)

    def test_an_earlier_answer_is_loaded_again(self):
        rec, _ = blueprint.validate(payload(answers={"mode": "team"}, notes={"cloud/sms": "Who gets them?"}), blueprint.load_catalog())
        data = json.loads(re.search(r"const DATA = (\{.*?\});\n", self.script(rec)).group(1))
        self.assertEqual(data["prefill"], rec)

    def test_main_opens_saves_and_reopens(self):
        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d):
            for i, mode in enumerate(("solo", "team")):
                seen = {}

                def answer(url, mode=mode, seen=seen):
                    host, token = re.match(r"http://([^/]+)/([^/]+)/", url).groups()
                    c = http.client.HTTPConnection(host, timeout=5)
                    c.request("GET", "/%s/" % token)
                    seen["page"] = c.getresponse().read().decode()
                    c.request("POST", "/%s/submit" % token, json.dumps(payload(answers={"mode": mode})), {"Origin": "http://" + host})
                    seen["status"] = c.getresponse().status
                with mock.patch.object(blueprint.webbrowser, "open", answer), mock.patch.object(blueprint, "can_open", lambda *a: (True, "")), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(blueprint.main(["--timeout", "5"]), 0)
                self.assertEqual(seen["status"], 200)
                self.assertIn("Approved.", out.getvalue())
                self.assertEqual('"approved_at"' in seen["page"], i == 1, "the saved answers are loaded the second time")
            self.assertEqual(json.loads(pathlib.Path(blueprint.OUT).read_text())["answers"]["mode"], "team")

    def test_main_stops_after_the_timeout(self):
        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(blueprint, "can_open", lambda *a: (True, "")):
            self.assertEqual(blueprint.main(["--no-open", "--timeout", "0"]), 5)


class Writes(unittest.TestCase):
    def test_the_one_output_never_follows_a_symlink(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            root = pathlib.Path(d).resolve()
            self.assertEqual(blueprint.safe_out(root), root / "docs/business/BLUEPRINT.json")
            (root / "docs").symlink_to(other)
            with self.assertRaises(ValueError):
                blueprint.safe_out(root)

    def test_there_is_no_free_output_path(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            blueprint.main(["--out", "x.json"])
        with tempfile.TemporaryDirectory() as other, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(blueprint.main(["--svg", other]), 2)
            self.assertEqual(list(pathlib.Path(other).iterdir()), [])

    def test_pictures_replace_a_symlink_and_never_follow_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d).resolve()
            (root / "docs").mkdir()
            victim = root / "victim"
            victim.write_text("keep me")
            (root / "docs/blueprint-local.svg").symlink_to(victim)
            with contextlib.chdir(root):
                self.assertEqual(blueprint.main(["--svg", "docs"]), 0)
            self.assertEqual(victim.read_text(), "keep me")
            self.assertFalse((root / "docs/blueprint-local.svg").is_symlink())

    def test_summary_keeps_each_answer_on_one_line(self):
        cat = blueprint.load_catalog()
        rec, _ = blueprint.validate(payload(notes={"local/api": "a\nOPINION on argocd: b"}), cat)
        self.assertEqual(sum(x.startswith("OPINION") for x in blueprint.summary(rec, cat).splitlines()), 1)


class Wiring(unittest.TestCase):
    def text(self, rel):
        return re.sub(r"\s+", " ", (ROOT / rel).read_text())

    def test_start_opens_the_blueprint_and_keeps_the_dialog(self):
        t = self.text("plugins/pavedline/skills/start/SKILL.md")
        self.assertIn("scripts/blueprint/blueprint.py", t)
        self.assertIn("BLUEPRINT.json", t)
        self.assertIn("AskUserQuestion", t)

    def test_installs_are_not_skipped_after_the_page(self):
        self.assertIn("run the installs of section 1 that are still open", self.text("plugins/pavedline/skills/start/SKILL.md"))
        self.assertIn("first the installs still open", self.text("plugins/pavedline/skills/blueprint/SKILL.md"))

    def test_pace_is_honoured_by_the_shared_rules(self):
        t = self.text("plugins/pavedline/skills/state/references/step-rules.md")
        self.assertIn("BLUEPRINT.json", t)
        for s in ("`Pace: essentials`", "Only that line counts", "`essentials`", "`every`", "still gets its own decision record"):
            self.assertIn(s, t)
        self.assertIn("BLUEPRINT.json", self.text("plugins/pavedline/skills/system-design/SKILL.md"))

    def test_readme_shows_the_pictures_first(self):
        t = (ROOT / "README.md").read_text()
        for s in ("docs/blueprint-local.svg", "docs/blueprint-cloud.svg", "docs/blueprint-page.png"):
            self.assertIn(s, t)
            self.assertLess(t.index(s), t.index("## Install"), s)

    def test_scheduled_runs_are_drafts_and_self_contained(self):
        t = self.text("plugins/pavedline/skills/content-ops/references/scheduled-run.md")
        for s in ("Do not open web pages", "does not load", "never opens a pull request", "never writes `approved`", "/schedule", "research preview"):
            self.assertIn(s, t)
        self.assertIn("scheduled-run.md", self.text("plugins/pavedline/skills/content-ops/SKILL.md"))


if __name__ == "__main__":
    unittest.main()
