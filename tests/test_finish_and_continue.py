"""One piece of work per session, small records, visible agent names, and an upgrade for a project already started."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUG = ROOT / "plugins" / "pavedline"
HOOKS = PLUG / "scripts" / "hooks"
VERSION = json.loads((PLUG / ".claude-plugin/plugin.json").read_text())["version"]
STATE = "# State\n\nSTEP: 9 — Build\nWAVE: 1\nLAST: x\nNEXT: step 9 — build slice 1.2\nLEFT BEHIND: none\nMODE: solo\n"


def git(d, *a):
    r = subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name) / "p"
        self.data = pathlib.Path(self.tmp.name) / "data"
        (self.dir / "decisions").mkdir(parents=True)
        self.write("STATE.md", STATE)
        git(self.dir, "init", "-q")
        self.commit()

    def write(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self):
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "x", "--allow-empty")

    def stamp(self, version=VERSION):
        self.write(".pavedline.json", json.dumps({"version": version}))

    def hook(self, script, **event):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        env.update(CLAUDE_PLUGIN_DATA=str(self.data), CLAUDE_PLUGIN_ROOT=str(PLUG))
        r = subprocess.run([sys.executable, str(HOOKS / script)], capture_output=True, text=True, env=env,
                           input=json.dumps({"cwd": str(self.dir), "session_id": "s1", **event}))
        out = json.loads(r.stdout) if r.stdout.startswith("{") else {}
        return r, out

    def script(self, name, *args):
        return subprocess.run([sys.executable, str(PLUG / "scripts" / name), *args, "--repo", str(self.dir)],
                              capture_output=True, text=True)


class NextCommandTests(Project):
    """Every finished piece of work ends with the command to run next, printed by a hook, not by goodwill."""

    def start(self, source="startup"):
        return self.hook("session_start.py", hook_event_name="SessionStart", source=source)

    def stop(self, **k):
        return self.hook("stop_records.py", hook_event_name="Stop", **k)[1].get("systemMessage", "")

    def test_start_tells_the_person_and_claude(self):
        _, out = self.start()
        self.assertIn("/pavedline:continue", out["systemMessage"])
        self.assertIn("build slice 1.2", out["systemMessage"])
        ctx = out["hookSpecificOutput"]
        self.assertEqual(ctx["hookEventName"], "SessionStart")
        self.assertIn("one piece of work", ctx["additionalContext"])

    def test_stop_is_silent_until_the_state_moves(self):
        self.start()
        self.assertEqual(self.stop(), "")

    def test_stop_prints_the_command_once_the_piece_is_recorded(self):
        self.start()
        self.write("STATE.md", STATE.replace("slice 1.2", "slice 1.3"))
        self.assertNotIn("Next command", self.stop())  # not committed yet: not finished
        self.commit()
        msg = self.stop()
        for s in ("slice 1.3", "Next command: /pavedline-next", "/clear", "/pavedline:continue"):
            self.assertIn(s, msg)
        self.assertEqual(self.stop(), "")  # said once

    def test_resume_keeps_the_starting_point(self):
        self.start()
        self.write("STATE.md", STATE.replace("slice 1.2", "slice 1.3"))
        self.commit()
        self.start("compact")
        self.assertIn("Next command", self.stop())

    def test_a_note_that_is_not_a_new_next_step_is_not_a_finish(self):
        self.start()
        self.write("STATE.md", STATE.replace("LAST: x", "LAST: y"))
        self.commit()
        self.assertEqual(self.stop(), "")

    def test_long_or_hostile_next_line_is_clipped_and_cleaned(self):
        self.start()
        self.write("STATE.md", STATE.replace("slice 1.2", "\x1b[31m" + "z" * 5000))
        self.commit()
        msg = self.stop()
        self.assertLess(len(msg), 900)
        self.assertNotIn("\x1b", msg)

    def test_no_data_folder_or_a_strange_session_id_never_breaks_the_turn(self):
        r, _ = self.hook("stop_records.py", session_id="../../../etc/x")
        self.assertEqual(r.returncode, 0)
        self.hook("session_start.py", session_id="../../../etc/x")
        self.assertEqual({p.parent for p in self.data.rglob("*.txt")}, {self.data / "sessions"})

    def test_old_project_is_pointed_at_upgrade(self):
        self.assertIn("/pavedline:upgrade", self.start()[1]["systemMessage"])
        self.stamp()
        self.assertNotIn("/pavedline:upgrade", self.start()[1]["systemMessage"])
        self.stamp("0.1.0")
        self.assertIn("/pavedline:upgrade", self.start()[1]["systemMessage"])
        self.stamp("99.0.0")  # made by a newer Pavedline: never "upgrade" down
        self.assertNotIn("/pavedline:upgrade", self.start()[1]["systemMessage"])

    def test_next_is_shown_even_when_an_old_state_file_is_huge(self):
        self.write("STATE.md", "STEP: 9\nLAST: " + "x" * 9000 + "\nNEXT: build slice 7.7\n")
        self.assertIn("slice 7.7", self.start()[1]["hookSpecificOutput"]["additionalContext"])


class StateBudgetTests(Project):
    """60 lines was not a limit while a line could be 1,700 characters long."""

    def write_state(self, text):
        return self.hook("guard_state_size.py", tool_name="Write",
                         tool_input={"file_path": str(self.dir / "STATE.md"), "content": text})[0]

    def test_a_long_line_is_refused(self):
        self.stamp()
        r = self.write_state(STATE + "x" * 401 + "\n")
        self.assertEqual(r.returncode, 2)
        self.assertIn("401 characters", r.stderr)
        self.assertEqual(self.write_state(STATE + "x" * 400 + "\n").returncode, 0)

    def test_a_big_file_is_refused(self):
        self.stamp()
        self.assertEqual(self.write_state(STATE + ("y" * 300 + "\n") * 14).returncode, 2)

    def test_shrinking_an_oversized_file_is_always_allowed(self):
        self.stamp()
        self.write("STATE.md", STATE + ("y" * 900 + "\n") * 20)
        self.assertEqual(self.write_state(STATE + ("y" * 899 + "\n") * 19).returncode, 0)

    def test_removing_lines_from_a_file_over_the_line_cap_is_allowed(self):
        self.stamp()
        self.write("STATE.md", STATE + "z\n" * 100)
        self.assertEqual(self.write_state(STATE + "z\n" * 80).returncode, 0)
        self.assertEqual(self.write_state(STATE + "z\n" * 100).returncode, 2)
        self.assertEqual(self.write_state(STATE + "z\n" * 101).returncode, 2)

    def test_a_project_not_upgraded_yet_is_warned_never_blocked(self):
        r = self.write_state(STATE + "x" * 2000)
        self.assertEqual(r.returncode, 0)
        self.assertIn("/pavedline:upgrade", r.stdout)


class AgentNameTests(Project):
    def name(self, **ti):
        r, out = self.hook("agent_names.py", hook_event_name="PreToolUse", tool_name="Agent", tool_input=ti)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("hookSpecificOutput", out)  # it never allows, denies or changes the call
        return out.get("systemMessage")

    def test_the_name_and_the_task_are_shown(self):
        self.assertEqual(self.name(subagent_type="pavedline:reviewer", description="reviewer: slice 1.2"),
                         "Pavedline agent · reviewer · slice 1.2")
        self.assertEqual(self.name(description="look"), "Pavedline agent · general-purpose · look")
        self.assertEqual(self.name(subagent_type=5, description=None), "Pavedline agent · general-purpose")

    def test_silent_outside_a_project_and_clean_on_hostile_text(self):
        self.assertNotIn("\x1b", self.name(subagent_type="\x1b[2Jx", description="\x1b]0;a\x07"))
        (self.dir / "STATE.md").unlink()
        self.assertIsNone(self.name(subagent_type="x"))

    def test_registered_for_the_agent_tool(self):
        h = json.loads((PLUG / "hooks/hooks.json").read_text())["hooks"]["PreToolUse"]
        self.assertEqual([g["matcher"] for g in h if "agent_names.py" in json.dumps(g)], ["Agent|Task"])

    def test_every_report_opens_with_the_agent_name(self):
        for a in (PLUG / "agents").glob("*.md"):
            self.assertIn("`Agent: %s · Model: <model> · Task: " % a.stem, a.read_text(), a.stem)

    def test_builder_report_sent_by_hand_back_is_the_one_judged(self):
        t = self.dir / "agent.jsonl"
        good = "Agent: builder\nStatus: BLOCKED — docker"
        t.write_text(json.dumps({"message": {"content": [
            {"type": "tool_use", "name": "SubagentHandback", "input": {"message": good}}]}}) + "\n")
        ev = dict(hook_event_name="SubagentStop", agent_type="pavedline:builder", last_assistant_message="Report sent.")
        self.assertEqual(self.hook("check_builder_report.py", agent_transcript_path=str(t), **ev)[1], {})
        t.write_text(t.read_text().replace("BLOCKED", "FINE"))
        self.assertIn("Status", self.hook("check_builder_report.py", agent_transcript_path=str(t), **ev)[1]["systemMessage"])
        self.assertIn("Status", self.hook("check_builder_report.py", agent_transcript_path="/nope", **ev)[1]["systemMessage"])


class RecordsTests(Project):
    def decision(self, n, title, status="accepted", body=""):
        self.write("decisions/%04d-%s.md" % (n, title.lower().replace(" ", "-")),
                   "# %04d. %s\n\n- Date: 2026-01-01\n- Status: %s\n%s" % (n, title, status, body))

    def test_index_has_one_line_per_decision(self):
        self.decision(1, "Product statement")
        self.decision(2, "Sign in", "superseded by 0003")
        self.decision(3, "Sign | in again", "accepted; amended by 0004 (a very long story " + "x" * 400 + ")")
        self.write("decisions/0000-template.md", "# NNNN. Title\n")
        self.assertEqual(self.script("records.py", "index").returncode, 0)
        t = (self.dir / "decisions/INDEX.md").read_text()
        rows = [l for l in t.splitlines() if re.match(r"- \d{4}", l)]
        self.assertEqual(len(rows), 3)
        self.assertLess(max(map(len, rows)), 200)
        self.assertIn("superseded by 0003", rows[1])
        self.assertEqual(self.script("records.py", "index", "--check").returncode, 0)
        self.decision(4, "New")
        self.assertEqual(self.script("records.py", "index", "--check").returncode, 1)

    def test_check_reports_what_is_over_budget(self):
        self.assertEqual(self.script("records.py", "check").returncode, 0)
        self.write("STATE.md", STATE + "z" * 1000)
        self.write("GLOSSARY.md", "g" * 60000)
        r = self.script("records.py", "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("over: STATE.md", r.stdout)
        self.assertIn("search, do not read whole: GLOSSARY.md", r.stdout)

    def test_too_many_carried_items(self):
        self.write("STATE.md", STATE.replace("LEFT BEHIND: none", "LEFT BEHIND:\n" + "  - C1 · x\n" * 11))
        r = self.script("records.py", "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("11 carried items (limit 10)", r.stdout)

    def test_a_waiting_line_needs_a_kind(self):
        self.write("WAITING.md", "# Waiting\n\n- F1 · account · open Stripe · x · y\n- F2 · click the button · x · y\n"
                                 "- F3 the old way\n- F4 · Taste · the colours · x · y\n    - F9 · an example · x · y\n")
        r = self.script("records.py", "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("waiting without a kind: F2, F3 (account, money, key, approval, production or taste)", r.stdout)
        self.assertNotIn("the records fit", r.stdout)
        self.write("WAITING.md", "- F2 · approval · install kind · x · y\n")
        self.assertEqual(self.script("records.py", "check").returncode, 0)

    def test_a_long_list_without_kinds_is_cut(self):
        self.write("WAITING.md", "".join("- F%d · x\n" % i for i in range(1, 500)))
        out = self.script("records.py", "check").stdout
        self.assertIn("F20 and 479 more", out)
        self.assertNotIn("F21,", out)

    def test_archive_keeps_every_byte_and_never_overwrites(self):
        self.write("STATE.md", STATE + "z" * 1000)
        a = self.script("records.py", "archive-state")
        b = self.script("records.py", "archive-state")
        paths = [re.search(r"archived: (\S+)", r.stdout).group(1) for r in (a, b)]
        self.assertNotEqual(*paths)
        for p in paths:
            self.assertEqual((self.dir / p).read_text(), STATE + "z" * 1000)


class UpgradeTests(Project):
    def test_dry_run_writes_nothing(self):
        r = self.script("upgrade_project.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.dir, "status", "--porcelain"), "")
        self.assertIn("would create: .pavedline.json", r.stdout)
        self.assertIn("step 9 — build slice 1.2", r.stdout)

    def test_apply_adds_and_never_changes_what_exists(self):
        self.write("CLAUDE.md", "mine\n")
        self.write("decisions/0001-auth.md", "# 0001. Sign-in with Clerk\n\n- Status: accepted\n")
        self.commit()
        r = self.script("upgrade_project.py", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        changed = git(self.dir, "status", "--porcelain", "-uall").splitlines()
        self.assertTrue(changed)
        self.assertTrue(all(l.startswith("??") for l in changed), changed)
        self.assertEqual(json.loads((self.dir / ".pavedline.json").read_text())["version"], VERSION)
        self.assertIn("0001", (self.dir / "decisions/INDEX.md").read_text())
        self.assertTrue((self.dir / "docs/CARRIED.md").is_file())
        self.commit()
        self.assertIn("up to date", self.script("upgrade_project.py").stdout)

    def test_a_file_where_a_folder_is_needed_leaves_nothing_behind(self):
        self.write("docs", "a file\n")
        self.commit()
        r = self.script("upgrade_project.py", "--apply")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(git(self.dir, "status", "--porcelain"), "")

    def test_old_waiting_lines_are_reported_and_left_alone(self):
        self.write("WAITING.md", "- F7 · create the administrator · x · y\n")
        self.commit()
        r = self.script("upgrade_project.py", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("waiting without a kind: F7", r.stdout)
        self.assertNotIn("to shorten", r.stdout)
        self.assertEqual((self.dir / "WAITING.md").read_text(), "- F7 · create the administrator · x · y\n")
        self.commit()
        self.assertNotIn("up to date", self.script("upgrade_project.py").stdout)

    def test_self_testing_is_offered_only_where_it_fits(self):
        needs = ("apps/web/package.json", "services/api/pyproject.toml", "scripts/deploy_local.sh", "infra/k8s/apps/logto/values.yaml")
        for rel in needs:
            self.write(rel, "x\n")
        self.commit()
        r = self.script("upgrade_project.py", "--apply")
        self.assertIn("can add: self-testing", r.stdout)
        self.assertFalse((self.dir / "scripts/journeys.sh").exists())
        self.commit()
        self.assertIn("up to date", self.script("upgrade_project.py").stdout)   # an offer, not a debt
        for rel in needs:
            (self.dir / rel).rename(self.dir / "away")
            if rel.startswith(("services", "infra")):
                (self.dir / rel).parent.rmdir()
            self.assertNotIn("can add", self.script("upgrade_project.py").stdout, rel)
            (self.dir / rel).parent.mkdir(exist_ok=True)
            (self.dir / "away").rename(self.dir / rel)
        self.write("scripts/journeys.sh", "x\n")
        self.assertNotIn("can add", self.script("upgrade_project.py").stdout)

    def test_the_self_testing_guide_names_every_file(self):
        t = self.guide()
        pack = PLUG / "stacks/nextjs-fastapi"
        block = re.search(r"    logto_paths:\n((?:      - .*\n)+)", (pack / "pack.yaml").read_text()).group(1)
        paths = re.findall(r"- (\S+)", block)
        self.assertGreater(len(paths), 9)
        for rel in paths + ["scripts/local_signin.py", *re.findall(r"^- `([^`]+)`", t.split("## 3.")[1].split("## 4.")[0], re.M)]:
            self.assertIn("`%s`" % rel, t)
            self.assertTrue((pack / "files" / rel).exists(), rel)
        for rel in ("scripts/deploy_local.sh", "scripts/local_secrets.sh", "infra/k8s/apps/api/values-local.yaml",
                    "infra/k8s/apps/web/values-local.yaml", "apps/web/package.json", "pnpm-lock.yaml"):
            self.assertIn("- `%s`" % rel, t)
        for needle in ("--diff-filter=A", "cp -Rp", "`RUN.md`", "`docs/architecture/STACK-SOURCES.md`",
                       "`.github/pull_request_template.md`"):   # found by following the guide on a v0.2.2 product
            self.assertIn(needle, t)

    def test_the_upgrade_offers_it_and_changes_no_code(self):
        t = (PLUG / "skills/upgrade/SKILL.md").read_text()
        for needle in ("references/self-testing.md", "can add: self-testing", "docs/intent/", "Status: accepted",
                       "waiting without a kind", "docs/CARRIED.md"):
            self.assertIn(needle, t)
        self.assertIn("keeps its own sign-in", self.guide())
        self.assertNotIn("${CLAUDE_SKILL_DIR}", t)     # it would write this computer's path into the product
        self.assertRegex(t, r"## \d\. WAITING.md")     # its own section: also for a project with a short STATE.md
        self.assertEqual([int(x) for x in re.findall(r"^## (\d+)\.", t, re.M)], list(range(1, 9)))

    def guide(self):
        return (PLUG / "skills/upgrade/references/self-testing.md").read_text()

    def test_other_template_files_are_listed_not_added(self):
        r = self.script("upgrade_project.py", "--apply")
        self.assertIn("optional: scripts/pr_checks.py", r.stdout)
        self.assertFalse((self.dir / "scripts/pr_checks.py").exists())

    def test_refuses_a_dirty_tree_a_non_project_a_symlink_and_a_newer_project(self):
        self.write("STATE.md", STATE + "dirty\n")
        r = self.script("upgrade_project.py", "--apply")
        self.assertEqual(r.returncode, 1)
        self.assertIn("commit", r.stderr)
        self.commit()
        (self.dir / ".pavedline.json").symlink_to("/tmp/nowhere-pavedline")
        self.commit()
        self.assertEqual(self.script("upgrade_project.py", "--apply").returncode, 1)
        (self.dir / ".pavedline.json").unlink()
        self.stamp("99.0.0")
        self.commit()
        self.assertEqual(self.script("upgrade_project.py", "--apply").returncode, 1)
        (self.dir / "STATE.md").unlink()
        self.assertEqual(self.script("upgrade_project.py").returncode, 1)

    def test_new_project_is_stamped(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(PLUG / "scripts/start_project.py"), "--target", d, "--name", "x",
                                "--mode", "solo"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads((pathlib.Path(d) / ".pavedline.json").read_text())["version"], VERSION)


class WaveLimitTests(Project):
    def plan(self, n):
        self.write("docs/spec/SPEC.md", "".join("AT-%03d x\n" % i for i in range(1, n + 1)))
        self.write("docs/plans/2026-01-01-wave-1.md", "# Wave 1\n\n" + "".join(
            "### Slice 1.%d: s\nTests: AT-%03d\nSurfaces: api\nBranch: b%d\nDepends on: none\n\n" % (i, i, i)
            for i in range(1, n + 1)))
        self.commit()
        return subprocess.run([sys.executable, str(PLUG / "scripts/plan_graph.py"), "check"], cwd=self.dir,
                              capture_output=True, text=True)

    def test_a_new_wave_has_at_most_six_slices(self):
        self.assertEqual(self.plan(6).returncode, 0)
        r = self.plan(7)
        self.assertEqual(r.returncode, 1)
        self.assertIn("7 slices (limit 6)", r.stdout + r.stderr)

    def test_a_wave_already_being_built_is_left_alone(self):
        self.plan(7)
        git(self.dir, "commit", "-qm", "Slice 1.1: s", "--allow-empty")
        r = self.plan(7)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class RuleTests(unittest.TestCase):
    """The words the agents follow."""

    def read(self, rel):
        return (PLUG / rel).read_text(encoding="utf-8")

    def test_skills_exist(self):
        for n in ("continue", "upgrade"):
            self.assertTrue((PLUG / "skills" / n / "SKILL.md").is_file(), n)

    def test_steps_do_not_read_every_decision(self):
        t = self.read("skills/state/references/step-rules.md")
        self.assertNotIn("every file in `decisions/`", t)
        self.assertIn("decisions/INDEX.md", t)

    def test_a_step_can_always_end(self):
        t = self.read("skills/state/references/finish-rules.md")
        for s in ("DONE", "DONE, WITH CARRIED ITEMS", "BLOCKED", "docs/CARRIED.md", "at most 6 slices", "two fix rounds",
                  "Agents:", "Next command:"):
            self.assertIn(s, t)

    def test_looking_is_pavedlines_work(self):
        t = self.read("skills/state/references/finish-rules.md")
        for kind in ("account", "money", "key", "approval", "production", "taste"):
            self.assertIn("`%s`" % kind, t)
            self.assertIn("`%s`" % kind, self.read("templates/WAITING.md"))
        self.assertIn("never goes to `WAITING.md`", t)
        self.assertNotIn("A founder-only check", t)

    def test_every_place_uses_the_same_waiting_format(self):
        for rel in ("templates/WAITING.md", "templates/docs/production/NEEDS.md", "skills/state/SKILL.md", "skills/start/SKILL.md",
                    "skills/doctor/SKILL.md", "skills/competitor-teardown/SKILL.md", "skills/go-to-production/SKILL.md"):
            self.assertIn("Fn · kind · what · where/how · what it unblocks", self.read(rel), rel)
        for p in PLUG.rglob("*.md"):
            self.assertNotIn("Fn · what", p.read_text(), p)
        for line in re.findall(r"- F\d+ · .*", self.read("templates/WAITING.md")):
            self.assertRegex(line, r"^- F\d+ · (account|money|key|approval|production|taste) · ")

    def test_no_step_carries_on_in_the_same_window(self):
        for p in (PLUG / "skills").glob("*/SKILL.md"):
            self.assertNotRegex(p.read_text(), r"then ask(:| \*\*|:? \"?)\s*\*?\*?\"?go\?", p.parent.name)

    def test_next_command_clears_then_continues(self):
        h = json.loads(self.read("hooks/hooks.json"))
        self.assertEqual(h["modules"], ["./next.js"])
        js = self.read("hooks/next.js")
        self.assertIn("pavedline-next", js)
        self.assertLess(js.index("command: 'clear'"), js.index("command: 'pavedline:continue'"))
        self.assertNotIn("prompt.submit", js)  # refused for a text that starts with / (seen live, Claude Code 2.1.358)


if __name__ == "__main__":
    unittest.main()
