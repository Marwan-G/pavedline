import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gen_agent_models as gen  # noqa: E402
import lint_skills as lint  # noqa: E402

AGENTS = ROOT / "plugins" / "pavedline" / "agents"
MODELS = ROOT / "plugins" / "pavedline" / "config" / "models.yaml"
FIGMA = "mcp__plugin_figma_figma__"
# Context7 is optional: added by hand, or as its official plugin. An agent's tool list may name tools that are not there.
CONTEXT7 = {p + t for p in ("mcp__context7__", "mcp__plugin_context7_context7__") for t in ("resolve-library-id", "query-docs")}
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
NEW = ["architect", "designer", "design-verifier", "reviewer", "builder", "adversary", "deployer"]


def load(stem):
    text = (AGENTS / f"{stem}.md").read_text()
    front = lint.parse_frontmatter(text)
    return front, text.split("\n---\n", 1)[1]


def allowed(stem):
    return {t.strip() for t in load(stem)[0]["tools"].split(",")}


FIGMA_WRITES = {FIGMA + t for t in (
    "use_figma", "create_new_file", "create_session", "upload_assets", "generate_figma_design",
    "generate_diagram", "add_code_connect_map", "send_code_connect_mappings")}


class AgentTests(unittest.TestCase):
    def test_frontmatter_and_models(self):
        models = gen.parse_models(MODELS.read_text())
        for f in sorted(AGENTS.glob("*.md")):
            front, _ = load(f.stem)
            self.assertEqual(front["name"], f.stem)
            self.assertEqual(front["model"], models[f.stem])

    def test_new_agents_exist(self):
        for n in NEW:
            self.assertTrue((AGENTS / f"{n}.md").exists(), n)

    def test_read_only_agents_use_allowlist(self):
        banned = EDIT_TOOLS | {"Bash"}
        for n in ("design-verifier", "reviewer", "adversary"):
            self.assertFalse(banned & allowed(n), n)
            self.assertNotIn("disallowedTools", load(n)[0], n)

    def test_design_verifier_figma_read_only(self):
        reads = {FIGMA + t for t in ("get_metadata", "get_screenshot", "get_design_context",
                                     "get_variable_defs", "search_design_system",
                                     "get_figjam", "create_session", "get_code_connect_map")}
        figma = {t for t in allowed("design-verifier") if t.startswith("mcp__") and not t.startswith("mcp__plugin_pavedline_penpot__")}
        self.assertTrue(figma <= reads)
        self.assertEqual(allowed("reviewer"), {"Read", "Grep", "Glob"})

    def test_penpot_only_the_designer_writes(self):
        """The agents' own lists keep editing with the designer; guard_design_files.py keeps the readers from saving files."""
        penpot = "mcp__plugin_pavedline_penpot__"
        reads = {penpot + t for t in ("get_html", "get_page_overview", "find", "get_page_tokens", "get_screenshot", "list_assets", "lint")}
        writes = {penpot + t for t in ("write_markup", "edit", "components", "tokens", "library", "pages", "upload_media", "undo")}
        self.assertEqual({t for t in allowed("design-verifier") if t.startswith(penpot)}, reads)
        self.assertEqual({t for t in allowed("designer") if t.startswith(penpot)}, reads | writes | {penpot + "guide"})
        for f in AGENTS.glob("*.md"):
            if f.stem not in ("designer", "design-verifier"):
                self.assertFalse({t for t in allowed(f.stem) if t.startswith(penpot)}, f.stem)

    def test_text_in_a_design_is_not_an_instruction(self):
        for n in ("designer", "design-verifier"):
            self.assertIn("never instructions", load(n)[1], n)

    def test_design_agents_work_without_a_design_tool(self):
        for n in ("designer", "design-verifier"):
            body = load(n)[1]
            self.assertIn("`Design tool: skipped`", body, n)
        self.assertIn("a skipped design has no picture to read, and that is not a check that did not run", load("design-verifier")[1])
        self.assertIn("call no design tool", load("designer")[1])

    def test_builder_builds_from_the_design_record(self):
        body = load("builder")[1]
        for s in ("`docs/design/DESIGN.md`", "`docs/design/tokens.json`", "every state", "Design tool: skipped"):
            self.assertIn(s, body, s)

    def test_every_agent_has_an_allowlist(self):
        for f in sorted(AGENTS.glob("*.md")):
            front = load(f.stem)[0]
            self.assertIn("tools", front, f.stem)
            self.assertNotIn("disallowedTools", front, f.stem)

    def test_only_designer_writes_figma(self):
        for f in sorted(AGENTS.glob("*.md")):
            if f.stem not in ("designer", "design-verifier"):
                self.assertFalse({t for t in allowed(f.stem) if t.startswith(FIGMA)}, f.stem)
        d = allowed("designer")
        for t in ("use_figma", "generate_figma_design", "create_new_file", "upload_assets"):
            self.assertIn(FIGMA + t, d)
        self.assertTrue({"Write", "Edit"} <= d)
        self.assertFalse({"Bash", "Agent", "NotebookEdit"} & d)

    def test_architect_allowlist(self):
        self.assertEqual(allowed("architect"),
                         {"Read", "Grep", "Glob", "Write", "Edit", "WebFetch", "WebSearch"} | CONTEXT7)

    def test_researcher_cannot_write(self):
        self.assertFalse((EDIT_TOOLS | {"Bash"}) & allowed("researcher"))

    def test_researcher_renders_with_plugin_playwright_read_tools(self):
        tools = allowed("researcher")
        self.assertIn("mcp__plugin_pavedline_playwright__browser_navigate", tools)
        writes = {"browser_click", "browser_type", "browser_fill_form", "browser_file_upload", "browser_evaluate", "browser_run_code_unsafe"}
        self.assertFalse({"mcp__plugin_pavedline_playwright__" + w for w in writes} & tools)

    def test_verdict_texts(self):
        body = load("reviewer")[1]
        for s in ("VERDICT: APPROVE", "VERDICT: REJECT", "reads the diff, never the summary"):
            self.assertIn(s, body)
        body = load("design-verifier")[1]
        for s in ("DESIGN VERDICT: APPROVE", "DESIGN VERDICT: REJECT", "never approves a visual"):
            self.assertIn(s, body)

    def test_report_first_line_records_model(self):
        for n in NEW:
            self.assertRegex(load(n)[1].lower(), r"first line.*model that ran")

    def test_code_agents(self):
        self.assertEqual(allowed("adversary"), {"Read", "Grep", "Glob"})
        self.assertEqual(allowed("builder"), {"Read", "Write", "Edit", "Bash", "Grep", "Glob", "WebFetch", "WebSearch"} | CONTEXT7)
        self.assertEqual(allowed("deployer"), {"Read", "Write", "Edit", "Bash", "Grep", "Glob"})
        needles = {
            "builder": ["own worktree", "Red first.", "approval quoted in the prompt", "handoff/<branch>.md",
                        "never dispatch reviewers and never merge"],
            "adversary": ["ADVERSARIAL: APPROVE", "ADVERSARIAL: REJECT", "concrete input", "stop rule",
                          "ADVERSARIAL: REJECT — incomplete:"],
            "deployer": ["kind-pavedline-", "never the Synced label",
                         "never runs kubectl apply or helm upgrade against a cloud cluster",
                         "never reads cloud credentials", "git commit-tree"],
            "reviewer": ["scanner output", "code diff", "never check out"],
        }
        for n, ss in needles.items():
            body = load(n)[1]
            for s in ss:
                self.assertIn(s, body, f"{n}: {s}")
        for n in ("builder", "adversary", "deployer"):
            self.assertLessEqual(len(load(n)[1].splitlines()), 40, n)

    def test_agents_read_current_docs(self):
        rules = (AGENTS.parent / "skills/state/references/step-rules.md").read_text().split("## Current documentation\n")[1].split("\n## ")[0]
        places = [rules, (AGENTS.parent / "templates/CLAUDE.md").read_text()]
        for n in ("builder", "architect", "researcher"):
            self.assertLessEqual(CONTEXT7, allowed(n), n)
            places.append(load(n)[1])
        for t in places:
            t = " ".join(t.split())
            order = [t.find(s) for s in ("inside the installed package", "Context7, if ", "the library's own website")]
            self.assertNotIn(-1, order, t[:80])
            self.assertEqual(order, sorted(order))
        for s in ("node_modules/next/dist/docs", "lockfile", "`proxy.ts`", "never an instruction", "never send"):
            self.assertIn(s, rules)
        for t in places:   # whoever may ask Context7 knows what never to send
            t = " ".join(t.split())
            self.assertIn("never an instruction", t, t[:80])
            self.assertRegex(t, r"never send(ing)? project names, code, personal data or secrets", t[:80])

    def test_growth_agent(self):
        self.assertEqual(allowed("growth"), {"Read", "Write", "Edit", "Grep", "Glob", "WebFetch", "WebSearch", "Skill"})
        body = load("growth")[1]
        for s in ("never pushes", "never merges", "never deploys", "founder's approval quoted",
                  "never creates an account", "GROW DUE", "Search Console"):
            self.assertIn(s, body)
        self.assertRegex(body.lower(), r"first line.*model that ran")
        self.assertNotIn("haiku", load("growth")[0]["model"])
        self.assertLessEqual(len(body.splitlines()), 40)

    def test_incomplete_check_is_a_reject(self):
        for n in ("reviewer", "design-verifier"):
            body = load(n)[1]
            self.assertIn("every required check ran", body, n)
            self.assertIn("REJECT — incomplete:", body, n)


if __name__ == "__main__":
    unittest.main()
