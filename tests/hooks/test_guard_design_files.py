"""guard_design_files.py: the Penpot connector can save files; only pictures and tokens under docs/design may be saved."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOOK = ROOT / "plugins/pavedline/scripts/hooks/guard_design_files.py"
TOOL = "mcp__plugin_pavedline_penpot__"


class GuardDesignFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name).resolve() / "product"
        (self.dir / "docs/design").mkdir(parents=True)

    def run_hook(self, tool, agent=None, **tool_input):
        event = {"hook_event_name": "PreToolUse", "tool_name": TOOL + tool, "tool_input": tool_input, "cwd": str(self.dir)}
        if agent:
            event.update(agent_id="a1", agent_type=agent)
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.dir)}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True, env=env).returncode

    def test_a_call_that_saves_nothing_passes(self):
        self.assertEqual(self.run_hook("get_screenshot", "pavedline:design-verifier", shapeId="1"), 0)

    def test_the_checker_saves_nothing(self):
        for agent in ("pavedline:design-verifier", "design-verifier"):
            self.assertEqual(self.run_hook("get_screenshot", agent, outputPath=str(self.dir / "docs/design/a.png")), 2)

    def test_the_designer_saves_only_under_docs_design(self):
        ok = [str(self.dir / "docs/design/screens/a.png"), "docs/design/tokens.json"]
        bad = [str(self.dir / "package.json"), str(self.dir / "docs/design/../../package.json"), "package.json",
               str(self.dir / "docs/design-other/a.png"), "~/.claude/settings.json", str(self.dir / "docs/design")]
        for path in ok:
            self.assertEqual(self.run_hook("get_page_tokens", "pavedline:designer", outputPath=path), 0, path)
        for path in bad:
            for agent in ("pavedline:designer", None):
                self.assertEqual(self.run_hook("get_page_tokens", agent, outputPath=path, overwrite=True), 2, path)

    def test_a_link_does_not_lead_out(self):
        (self.dir / "docs/design/out").symlink_to(self.dir.parent)
        self.assertEqual(self.run_hook("get_screenshot", "pavedline:designer", outputPath=str(self.dir / "docs/design/out/a.png")), 2)

    def test_a_folder_is_a_place_to_save_too(self):
        """download_asset takes `dir` instead of `outputPath`."""
        self.assertEqual(self.run_hook("download_asset", dir=str(self.dir / "src"), ids=["1"]), 2)
        self.assertEqual(self.run_hook("download_asset", dir=str(self.dir / "docs/design/screens"), ids=["1"]), 0)
        self.assertEqual(self.run_hook("download_asset", dir=str(self.dir / "docs/design"), ids=["1"]), 0)
        self.assertEqual(self.run_hook("download_asset", outputPath="docs/design/a.png", dir="src"), 2)
        self.assertEqual(self.run_hook("download_asset", "pavedline:design-verifier", dir="docs/design"), 2)

    def test_dots_after_a_link_do_not_lead_out(self):
        (self.dir / "docs/design/sub").mkdir()
        (self.dir / "x").symlink_to(self.dir / "docs/design/sub")
        self.assertEqual(self.run_hook("get_page_tokens", outputPath=str(self.dir) + "/x/../escaped.json"), 2)

    def test_a_path_of_another_kind_is_refused(self):
        self.assertEqual(self.run_hook("get_screenshot", "pavedline:designer", outputPath=["a"]), 2)

    def test_it_is_registered(self):
        hooks = json.loads((ROOT / "plugins/pavedline/hooks/hooks.json").read_text())["hooks"]["PreToolUse"]
        mine = [h for h in hooks if "guard_design_files.py" in h["hooks"][0]["command"]]
        self.assertEqual([h["matcher"] for h in mine], [TOOL + ".*"])


if __name__ == "__main__":
    unittest.main()
