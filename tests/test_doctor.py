import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins/pavedline/scripts"))
import doctor  # noqa: E402

ALL_IDS = [
    "superpowers@claude-plugins-official",
    "mattpocock-skills@claude-plugins-official",
    "product-management@knowledge-work-plugins",
    "pavedline@pavedline",
]
UIUX = "ui-ux-pro-max@ui-ux-pro-max-skill"
FIGMA = "figma@claude-plugins-official"
CONTEXT7 = "context7@claude-plugins-official"


def listing(ids, enabled=True):
    return json.dumps([{"id": i, "version": "1", "scope": "user", "enabled": enabled, "installPath": "x"} for i in ids])


GOOD_HELM = lambda: "v4.3.1"  # noqa: E731


def fake_which(missing=()):
    return lambda name: None if name in missing else "/usr/bin/" + name


def by_name(checks):
    return {c.name: c for c in checks}


class DoctorTests(unittest.TestCase):
    def test_missing_kind_is_required_failure(self):
        c = by_name(doctor.check_tools(which=fake_which({"kind"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM))["kind"]
        self.assertFalse(c.ok)
        self.assertTrue(c.required)
        self.assertIn("kind", c.fix)
        self.assertEqual(c.fix, "brew install kind")

    def test_non_mac_gives_docs_url(self):
        c = by_name(doctor.check_tools(which=fake_which({"kind"}), platform="Linux", docker_ok=lambda: True, helm_version=GOOD_HELM))["kind"]
        self.assertTrue(c.fix.startswith("https://"))

    def test_optional_tools_not_required(self):
        checks = by_name(doctor.check_tools(which=fake_which({"uv", "colima", "tofu", "terraform"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM))
        for n in ("uv", "colima", "tofu or terraform"):
            self.assertFalse(checks[n].ok)
            self.assertFalse(checks[n].required)

    def test_tofu_or_terraform_either_satisfies(self):
        for have, missing in (("tofu", "terraform"), ("terraform", "tofu")):
            checks = by_name(doctor.check_tools(which=fake_which({missing}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM))
            self.assertTrue(checks["tofu or terraform"].ok, have)
            self.assertFalse(checks["tofu or terraform"].required)
        checks = by_name(doctor.check_tools(which=fake_which({"tofu", "terraform"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM))
        self.assertFalse(checks["tofu or terraform"].ok)
        self.assertIn("opentofu", checks["tofu or terraform"].fix)

    def test_redocly_optional_for_step_5(self):
        c = by_name(doctor.check_tools(which=fake_which({"redocly"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM))["redocly"]
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertIn("npm install -g @redocly/cli@2.71.0", c.fix)

    def test_container_runtime(self):
        checks = by_name(doctor.check_tools(which=fake_which(), platform="Darwin", docker_ok=lambda: False, helm_version=GOOD_HELM))
        c = checks["container runtime"]
        self.assertFalse(c.ok)
        self.assertTrue(c.required)
        self.assertEqual(c.fix, "brew install colima docker && colima start --cpu 4 --memory 10")

    def test_plugins_detected(self):
        checks = doctor.check_plugins(listing(ALL_IDS))
        self.assertEqual(sorted(c.name for c in checks), sorted(ALL_IDS))
        self.assertTrue(all(c.ok for c in checks))

    def test_plugin_for_another_folder_is_not_available_here(self):
        data = json.loads(listing(ALL_IDS))
        for p in data:
            if p["id"] == "superpowers@claude-plugins-official":
                p.update(scope="local", projectPath="/elsewhere/other")
        checks = by_name(doctor.check_plugins(json.dumps(data), cwd=pathlib.Path("/work/acme")))
        c = checks["superpowers@claude-plugins-official"]
        self.assertFalse(c.ok)
        self.assertEqual(c.status, "not available here")
        self.assertIn("claude plugin install superpowers@claude-plugins-official --scope user", c.fix)
        self.assertIn("--scope project", c.fix)

    def test_project_scope_counts_for_its_own_directory(self):
        data = json.loads(listing(ALL_IDS))
        for p in data:
            if p["id"] == "superpowers@claude-plugins-official":
                p.update(scope="project", projectPath="/work/acme")
        for here, ok in (("/work/acme", True), ("/work/acme/api", True), ("/work/other", False)):
            c = by_name(doctor.check_plugins(json.dumps(data), cwd=pathlib.Path(here)))["superpowers@claude-plugins-official"]
            self.assertEqual(c.ok, ok, here)

    def test_optional_plugin_for_another_folder_is_not_available_here(self):
        data = json.loads(listing(ALL_IDS + ["impeccable@impeccable"]))
        data[-1].update(scope="local", projectPath="/elsewhere")
        c = doctor.check_optional_plugins(json.dumps(data), cwd=pathlib.Path("/work/acme"))[0]
        self.assertFalse(c.ok)
        self.assertEqual(c.status, "not available here")

    def test_disabled_plugin_not_present(self):
        checks = doctor.check_plugins(listing(ALL_IDS, enabled=False))
        self.assertTrue(all(not c.ok for c in checks))

    def test_missing_dependency_has_install_fix(self):
        checks = by_name(doctor.check_plugins(listing(ALL_IDS[:2] + ALL_IDS[3:])))
        c = checks["product-management@knowledge-work-plugins"]
        self.assertFalse(c.ok)
        self.assertIn("/plugin install product-management@knowledge-work-plugins", c.fix)
        self.assertIn("/plugin marketplace add anthropics/knowledge-work-plugins", c.fix)

    def test_figma_is_optional(self):
        """Figma is a choice at step 7. A plugin whose dependency is missing does not load, so it is not one."""
        deps = json.loads((ROOT / "plugins/pavedline/.claude-plugin/plugin.json").read_text())["dependencies"]
        self.assertNotIn(FIGMA, deps)
        self.assertNotIn(FIGMA, dict(doctor.PLUGINS))
        self.assertEqual(sorted(deps), sorted(i for i in dict(doctor.PLUGINS) if i != doctor.PAVEDLINE_ID))
        c = by_name(doctor.check_optional_plugins(listing(ALL_IDS)))[FIGMA]
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertEqual(c.fix, "/plugin install " + FIGMA)
        self.assertTrue(all(c.ok for c in doctor.check_plugins(listing(ALL_IDS))))

    def test_impeccable_is_optional_and_listed(self):
        names = [n for n, _ in doctor.OPTIONAL_PLUGINS]
        self.assertEqual(names, ["impeccable@impeccable", UIUX, FIGMA, "marketing@knowledge-work-plugins", CONTEXT7])
        c = doctor.check_optional_plugins(listing(ALL_IDS))[0]
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertIn("/plugin marketplace add pbakaus/impeccable", c.fix)
        self.assertIn("/plugin install impeccable@impeccable", c.fix)
        c = doctor.check_optional_plugins(listing(ALL_IDS + ["impeccable@impeccable"]))[0]
        self.assertTrue(c.ok)

    def test_ui_ux_pro_max_is_optional(self):
        c = doctor.check_optional_plugins(listing(ALL_IDS))[1]
        self.assertEqual(c.name, UIUX)
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertIn("/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill", c.fix)
        self.assertIn("/plugin install ui-ux-pro-max@ui-ux-pro-max-skill", c.fix)
        self.assertTrue(doctor.check_optional_plugins(listing(ALL_IDS + [UIUX]))[1].ok)

    def test_context7_is_optional_and_not_shipped(self):
        c = by_name(doctor.check_optional_plugins(listing(ALL_IDS)))[CONTEXT7]
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertEqual(c.fix, "/plugin install " + CONTEXT7)
        self.assertNotIn("context7", (ROOT / "plugins/pavedline/.mcp.json").read_text())
        self.assertNotIn("context7", (ROOT / "plugins/pavedline/.claude-plugin/plugin.json").read_text())
        faq = (ROOT / "docs/faq.md").read_text().split("**Does it collect data?**")[1].split("\n**")[0]
        self.assertIn("Context7", faq)
        self.assertIn("only if you install it", faq)
        self.assertIn(CONTEXT7, (ROOT / "docs/install.md").read_text())

    def test_inline_pavedline_enabled_is_ok(self):
        ids = ALL_IDS[:-1] + ["pavedline@inline"]
        c = by_name(doctor.check_plugins(listing(ids)))["pavedline@pavedline"]
        self.assertTrue(c.ok)
        self.assertEqual(c.status, "ok")

    def test_inline_pavedline_disabled_is_not_ok(self):
        data = json.loads(listing(ALL_IDS[:-1]))
        data.append({"id": "pavedline@inline", "enabled": False})
        c = by_name(doctor.check_plugins(json.dumps(data)))["pavedline@pavedline"]
        self.assertFalse(c.ok)
        self.assertEqual(c.status, "disabled")

    def test_disabled_dependency_has_enable_fix(self):
        data = json.loads(listing(ALL_IDS))
        for p in data:
            if p["id"] == "superpowers@claude-plugins-official":
                p["enabled"] = False
        c = by_name(doctor.check_plugins(json.dumps(data)))["superpowers@claude-plugins-official"]
        self.assertFalse(c.ok)
        self.assertEqual(c.status, "disabled")
        self.assertEqual(c.fix, "/plugin enable superpowers@claude-plugins-official")

    def test_absent_dependency_is_missing(self):
        c = by_name(doctor.check_plugins(listing(ALL_IDS[1:])))["superpowers@claude-plugins-official"]
        self.assertEqual(c.status, "missing")
        self.assertIn("/plugin install", c.fix)

    def test_invalid_json_is_claude_failure(self):
        checks = doctor.check_plugins("not json")
        self.assertEqual([c.name for c in checks], ["claude"])
        self.assertFalse(checks[0].ok)
        self.assertTrue(checks[0].required)
        self.assertIn("https://code.claude.com/docs/en/setup", checks[0].fix)

    def test_run_exit_codes(self):
        out = []
        ok = doctor.run(which=fake_which(), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM, listing_json=listing(ALL_IDS), out=out.append)
        self.assertEqual(ok, 0)
        self.assertIn("doctor: all required checks passed", out[-1])
        out = []
        bad = doctor.run(which=fake_which({"kind", "helm"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM, listing_json=listing(ALL_IDS), out=out.append)
        self.assertEqual(bad, 1)
        self.assertEqual(out[-1], "doctor: 2 required check(s) failed")

    def test_no_claude_on_path(self):
        out = []
        rc = doctor.run(which=fake_which({"claude"}), platform="Darwin", docker_ok=lambda: True, helm_version=GOOD_HELM, listing_json=None, out=out.append)
        self.assertEqual(rc, 1)
        self.assertTrue(any("claude" in l and "missing" in l for l in out))

    def test_helm_with_known_wait_bug_is_flagged(self):
        # helm v4.2.1 waits the full --timeout on every hook deletion (helm#32214): 40 minutes for Argo CD.
        c = by_name(doctor.check_tools(which=fake_which(), platform="Darwin", docker_ok=lambda: True,
                                       helm_version=lambda: "v4.2.1"))["helm"]
        self.assertFalse(c.ok)
        self.assertTrue(c.required)
        self.assertEqual(c.status, "too old (v4.2.1, need 4.2.2+)")
        self.assertEqual(c.fix, "brew upgrade helm")

    def test_helm_too_old_on_linux_gives_docs_url(self):
        c = by_name(doctor.check_tools(which=fake_which(), platform="Linux", docker_ok=lambda: True,
                                       helm_version=lambda: "v4.1.0"))["helm"]
        self.assertFalse(c.ok)
        self.assertTrue(c.fix.startswith("https://"))

    def test_helm_current_and_unparseable(self):
        for v, ok in (("v4.3.1", True), ("v4.2.2", True), ("v5.0.0", True), ("v3.18.0", False), (None, False), ("garbage", False)):
            c = by_name(doctor.check_tools(which=fake_which(), platform="Darwin", docker_ok=lambda: True,
                                           helm_version=lambda v=v: v))["helm"]
            self.assertEqual(c.ok, ok, v)

    def test_min_helm_comes_from_versions_env(self):
        env = (ROOT / "plugins/pavedline/scripts/local-cluster/versions.env").read_text()
        self.assertIn("HELM_MIN_VERSION=4.2.2", env)
        self.assertIn("helm/helm/issues/32214", env)
        self.assertEqual(doctor.helm_min_version(), (4, 2, 2))

    def test_plugin_dir_load_is_not_reported_missing(self):
        # Docs (code.claude.com/docs/en/plugins-reference#environment-variables, checked 2026-11-08): the plugin path
        # variables are not in the environment of commands run through the Bash tool, so the script's own location
        # is the signal: a plugin installed by Claude Code lives under ~/.claude/plugins/.
        home = pathlib.Path("/home/u")
        self.assertTrue(doctor.loaded_from_plugin_dir(pathlib.Path("/work/pavedline/plugins/pavedline/scripts/doctor.py"), home))
        self.assertFalse(doctor.loaded_from_plugin_dir(home / ".claude/plugins/cache/pavedline/pavedline/0.1.0/scripts/doctor.py", home))
        c = by_name(doctor.check_plugins(listing(ALL_IDS[:-1]), plugin_dir_load=True))["pavedline@pavedline"]
        self.assertTrue(c.ok)
        self.assertIn("--plugin-dir", c.status)
        c = by_name(doctor.check_plugins(listing(ALL_IDS[:-1]), plugin_dir_load=False))["pavedline@pavedline"]
        self.assertFalse(c.ok)
        self.assertEqual(c.status, "missing")

    def test_config_dir_env_moves_the_plugin_store(self):
        # CLAUDE_CONFIG_DIR: Claude Code then stores settings, history and plugins there (settings docs, 2026-11-09).
        home = pathlib.Path("/home/u")
        cfg = pathlib.Path("/cfg")
        self.assertFalse(doctor.loaded_from_plugin_dir(cfg / "plugins/cache/p/0.1.0/scripts/doctor.py", home, cfg))
        self.assertTrue(doctor.loaded_from_plugin_dir(home / ".claude/plugins/cache/p/scripts/doctor.py", home, cfg))

    def test_node_range_for_redocly(self):
        for v, ok in (("v22.12.0", True), ("v22.11.9", False), ("v24.1.0", True), ("v20.19.0", True),
                      ("v20.18.0", False), ("v21.7.0", False), ("v18.0.0", False), (None, False)):
            self.assertEqual(doctor.redocly_node_ok(v), ok, v)
        checks = by_name(doctor.check_tools(which=fake_which(), platform="Darwin", docker_ok=lambda: True,
                                            helm_version=GOOD_HELM, node_version=lambda: "v18.0.0"))
        c = checks["node (for redocly)"]
        self.assertFalse(c.ok)
        self.assertFalse(c.required)
        self.assertIn("22.12", c.fix)
        checks = by_name(doctor.check_tools(which=fake_which(), platform="Darwin", docker_ok=lambda: True,
                                            helm_version=GOOD_HELM, node_version=lambda: "v22.12.0"))
        self.assertTrue(checks["node (for redocly)"].ok)

    def test_env_local_must_be_git_ignored(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            self.assertEqual(doctor.check_env_local_ignored(root), [])  # not a git repo: nothing to check
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            self.assertEqual(doctor.check_env_local_ignored(root), [])  # no .env.local.example: nothing to check
            (root / ".env.local.example").write_text("KEY=\n")
            c = doctor.check_env_local_ignored(root)[0]
            self.assertFalse(c.ok)
            self.assertTrue(c.required)
            self.assertIn(".gitignore", c.fix)
            (root / ".gitignore").write_text(".env.local\n")
            self.assertTrue(doctor.check_env_local_ignored(root)[0].ok)


if __name__ == "__main__":
    unittest.main()
