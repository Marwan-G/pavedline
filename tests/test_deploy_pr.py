"""deploy_pr.py: pull request text reaches the deploy as arguments, never through a shell, and only the user's own text runs without a go."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins/pavedline"
SCRIPT = PLUGIN / "scripts/deploy_pr.py"
STUB = "#!%s\nimport json, os, sys\nd = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))\n" % sys.executable


class DeployPr(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = pathlib.Path(t.name)
        self.repo = self.tmp / "product"
        (self.repo / "scripts").mkdir(parents=True)
        (self.tmp / "bin").mkdir()
        self.tool(self.repo / "scripts/deploy_local.sh", "json.dump(sys.argv[1:], open(os.path.join(os.path.dirname(d), 'deployed'), 'w'))\nsys.exit(7)\n")
        self.tool(self.tmp / "bin/gh", "json.dump(sys.argv[1:], open(os.path.join(d, 'asked'), 'w'))\nsys.stdout.write(open(os.path.join(d, 'answer')).read())\nsys.exit(int(open(os.path.join(d, 'rc')).read()))\n")
        self.answer("Post-deploy check: http app.localtest.me /healthz 200\n")

    def tool(self, path, body):
        path.write_text(STUB + body)
        path.chmod(0o755)

    def answer(self, body, me="me", author="me", fork=False, editors=(), total=None, rc=0, raw=None):
        pr = {"author": author and {"login": author}, "isCrossRepository": fork, "body": body, "editor": None,
              "userContentEdits": {"totalCount": len(editors) if total is None else total,
                                   "nodes": [{"editor": e and {"login": e}} for e in editors]}}
        data = {"data": {"viewer": {"login": me}, "repository": {"pullRequest": pr}}}
        (self.tmp / "answer").write_text(json.dumps(data) if raw is None else raw)
        (self.tmp / "rc").write_text(str(rc))

    def go(self, *args, pr="12"):
        (self.tmp / "deployed").unlink(missing_ok=True)
        r = subprocess.run([sys.executable, str(SCRIPT), pr, "shop", "--repo", str(self.repo), *args], capture_output=True, text=True,
                           env={"PATH": "%s:/usr/bin:/bin" % (self.tmp / "bin"), "HOME": str(self.tmp)}, cwd=self.tmp)
        self.assertNotIn("Traceback", r.stderr)
        f = self.tmp / "deployed"
        return r, json.loads(f.read_text()) if f.exists() else None

    def test_own_lines_are_deployed_as_they_are(self):
        self.answer("## Gates\n\nPost-deploy check: <!-- one check per line:\n`http <host>` -->\n- `http app.localtest.me /healthz 200`\n"
                    "- kubectl-get web deployment/web --jsonpath={.status.readyReplicas} --equals=1\n\n## More\nhttp x y z\n", editors=["me", "me"])
        r, argv = self.go("--apps", "api,web")
        self.assertEqual(argv, ["shop", "--apps", "api,web", "--check", "http app.localtest.me /healthz 200", "--check",
                                "kubectl-get web deployment/web --jsonpath={.status.readyReplicas} --equals=1"])
        self.assertEqual(r.returncode, 7)   # the deploy's own exit code
        self.assertIn("http app.localtest.me /healthz 200", r.stdout)

    def test_shell_text_stays_text(self):
        line = "http app.localtest.me /healthz 200$(touch %s/owned)`touch %s/owned`'\"; touch %s/owned" % ((self.tmp,) * 3)
        self.answer("Post-deploy check: " + line)
        _, argv = self.go()
        self.assertEqual(argv, ["shop", "--check", line])   # deploy_local.sh rejects it; nothing ran it
        self.assertFalse((self.tmp / "owned").exists())

    def test_anyone_elses_text_waits_for_a_go(self):
        body = "Post-deploy check: http app.localtest.me /healthz 200"
        for why, kw in (("someone", {"author": "someone"}), ("fork", {"fork": True}), ("fork", {"fork": None}), ("helper", {"editors": ["me", "helper"]}),
                        ("author", {"author": None}), ("edited", {"editors": ["me", None]}), ("edited", {"editors": ["me"], "total": 101})):
            self.answer(body, **kw)
            r, argv = self.go()
            self.assertEqual((r.returncode, argv), (3, None), kw)
            self.assertIn(why, r.stdout)
            self.assertIn("http app.localtest.me /healthz 200", r.stdout)
            code = re.search(r"--approved ([0-9a-f]{12})", r.stdout).group(1)
            self.assertEqual(self.go("--approved", code)[1], ["shop", "--check", "http app.localtest.me /healthz 200"])
            self.answer(body + "\nhttp app.localtest.me /other 200", **kw)       # changed after the go
            r, argv = self.go("--approved", code)
            self.assertEqual((r.returncode, argv), (3, None))

    def test_what_cannot_be_read_never_deploys(self):
        good = "Post-deploy check: http app.localtest.me /healthz 200"
        for kw in ({"rc": 1}, {"raw": "not json"}, {"raw": '{"data": {"viewer": null, "repository": {"pullRequest": null}}}'}, {"raw": "[]"}):
            self.answer(good, **kw)
            r, argv = self.go()
            self.assertEqual((r.returncode, argv), (1, None), kw)
        for body in ("no field", "Post-deploy check:\n\n## Next\n", "Post-deploy check: a\n\nPost-deploy check: b\n", None):
            self.answer(body)
            r, argv = self.go()
            self.assertEqual((r.returncode, argv), (1, None), body)
        for pr in ("0", "-1", "12;id", "x"):
            self.assertEqual(self.go(pr=pr)[0].returncode, 2, pr)

    def test_a_person_sees_the_whole_line_or_none(self):
        self.answer("Post-deploy check: http app.localtest.me " + "'" * 606 + "/hidden 200", author="someone")
        r, argv = self.go()
        self.assertEqual((r.returncode, argv), (1, None))
        self.assertNotIn("--approved", r.stdout)

    def test_no_edit_history_asks(self):
        self.answer("Post-deploy check: http app.localtest.me /healthz 200")
        f = self.tmp / "answer"
        data = json.loads(f.read_text())
        data["data"]["repository"]["pullRequest"]["userContentEdits"] = None
        f.write_text(json.dumps(data))
        r, argv = self.go()
        self.assertEqual((r.returncode, argv), (3, None))

    def test_nothing_to_deploy(self):
        self.answer("Post-deploy check: none: no image, no sync")
        r, argv = self.go()
        self.assertEqual((r.returncode, argv), (0, None))
        self.assertIn("none", r.stdout)
        self.answer("Post-deploy check: none: no image, no sync", author="someone")
        self.assertEqual(self.go()[0].returncode, 3)

    def test_control_characters_are_not_printed(self):
        self.answer("Post-deploy check: http a.localtest.me /\x1b[2J 200", author="someone")
        self.assertNotIn("\x1b", self.go()[0].stdout)

    def test_one_question_for_text_author_and_edits(self):
        self.go()
        asked = " ".join(json.loads((self.tmp / "asked").read_text()))
        for s in ("viewer", "author", "isCrossRepository", "body", "userContentEdits", "number=12"):
            self.assertIn(s, asked)

    def test_the_agents_never_type_the_lines(self):
        for rel in ("skills/deploy/SKILL.md", "agents/deployer.md"):
            t = (PLUGIN / rel).read_text()
            self.assertIn("deploy_pr.py", t, rel)
            self.assertIn("never type", t, rel)
            self.assertNotIn("PR's `Post-deploy check:` text", t, rel)
            self.assertNotIn('--check "<check line>"', t, rel)


if __name__ == "__main__":
    unittest.main()
