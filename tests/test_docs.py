import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)|!\[[^\]]*\]\(([^)\s]+)\)|src=\"([^\"]+)\"")


def doc_files():
    files = [ROOT / "README.md", ROOT / "CREDITS.md", ROOT / "THIRD_PARTY_NOTICES.md"]
    files += sorted((ROOT / "docs").glob("*.md"))
    files += sorted((ROOT / "docs" / "steps").glob("*.md"))
    return files


class Docs(unittest.TestCase):
    def test_expected_files_exist(self):
        for rel in ("CREDITS.md", "THIRD_PARTY_NOTICES.md", "docs/environments.md", "docs/faq.md",
                    "docs/steps/00-start.md", "docs/steps/01-market.md",
                    "docs/steps/02-grill.md", "docs/steps/03-spec.md"):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_readme_links_resolve(self):
        for f in doc_files():
            text = f.read_text()
            for m in LINK.finditer(text):
                target = next(g for g in m.groups() if g)
                if re.match(r"^(https?:|mailto:|#)", target):
                    continue
                path = target.split("#")[0]
                self.assertTrue((f.parent / path).exists(), f"{f.name}: broken link {target}")

    def test_credits_cover_dependencies(self):
        credits = (ROOT / "CREDITS.md").read_text()
        manifest = json.loads((ROOT / "plugins/pavedline/.claude-plugin/plugin.json").read_text())
        for dep in manifest["dependencies"]:
            name = dep.split("@")[0]
            self.assertIn(name, credits, name)
        mcp = json.loads((ROOT / "plugins/pavedline/.mcp.json").read_text())
        for server in mcp["mcpServers"].values():
            for arg in server["args"]:
                if arg.startswith("@"):
                    self.assertIn(arg.rsplit("@", 1)[0], credits, arg)

    def test_readme_status_line(self):
        readme = (ROOT / "README.md").read_text()
        # the status line, the roadmap and the changelog follow VERSION, so a release cannot forget one of them
        version = (ROOT / "VERSION").read_text().strip()
        self.assertIn("The latest release is **v%s**" % version, readme)
        self.assertRegex((ROOT / "docs/roadmap.md").read_text(), r"\| \*\*v%s\*\* \|.*\| released \|" % re.escape(version.rsplit(".", 1)[0]))
        self.assertRegex((ROOT / "CHANGELOG.md").read_text(), r"(?m)^## %s — \d{4}-\d\d-\d\d$" % re.escape(version))
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual([p["version"] for p in market["plugins"] if p["name"] == "pavedline"], [version])

    def test_readme_sells_first_and_links_the_details(self):
        t = (ROOT / "README.md").read_text()
        order = ["## Build your SaaS from scratch to production", "docs/blueprint-page.png", "## Quick start",
                 "## What makes it different", "## It learns from its mistakes", "## Commands",
                 "## Why Pavedline exists", "## What we believe", "## What you get", "docs/blueprint-local.svg",
                 "docs/blueprint-cloud.svg", "docs/flow.svg", "## Is it for you?", "## Where it stands", "## Read more"]
        self.assertEqual([t.index(x) for x in order], sorted(t.index(x) for x in order))
        self.assertLessEqual(len(t.splitlines()), 240, "details belong in docs/, not in the README")
        for page in ("docs/install.md", "docs/what-you-get.md", "docs/roadmap.md", "docs/faq.md", "docs/architecture.md"):
            self.assertIn("](%s)" % page, t)

    def test_quick_start_adds_every_marketplace_a_dependency_needs(self):
        t = (ROOT / "README.md").read_text()
        quick = t.split("## Quick start")[1].split("\n## ")[0]
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        for m in market["allowCrossMarketplaceDependenciesOn"]:
            self.assertIn("claude plugin marketplace add anthropics/%s\n" % m, quick)
        for s in ("claude plugin marketplace add Marwan-G/pavedline\n", "claude plugin install pavedline@pavedline\n", "/pavedline:start"):
            self.assertIn(s, quick)
        self.assertLess(quick.index("marketplace add Marwan-G"), quick.index("plugin install"))

    def test_docs_say_what_it_sets_up(self):
        t = (ROOT / "docs/what-you-get.md").read_text()
        self.assertIn("## What it sets up on your machine", t)
        env = {}
        for line in (ROOT / "plugins/pavedline/scripts/local-cluster/versions.env").read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                k, _, v = line.partition("=")
                env[k] = v
        k8s = re.search(r"kindest/node:(v[\d.]+)@", env["KIND_NODE_IMAGE"]).group(1)
        for needle in [f"Kubernetes {k8s}", f"Helm chart {env['ARGOCD_CHART_VERSION']}",
                       f"Helm chart {env['CNPG_CHART_VERSION']}", f"localhost:{env['REGISTRY_PORT']}",
                       "kind-pavedline-<project>", "loopback only", "down.sh <project> --all", "**Tested on:**"]:
            self.assertIn(needle, t, needle)
        self.assertNotRegex(t, r"@[A-Z_]+@", "unfilled README placeholder")

    def test_penpot_is_explained_where_people_look(self):
        readme = (ROOT / "README.md").read_text()
        self.assertIn("**Every screen designed, for free.**", readme)
        self.assertLess(readme.index("Every screen designed, for free"), readme.index("## What makes it different"))
        self.assertNotIn("**Planned next:** draw your screens", readme)
        credits = (ROOT / "CREDITS.md").read_text()
        for project in ("https://github.com/penpot/penpot)", "https://github.com/juanfran/penpot-tools)"):
            self.assertIn(project, credits)
        self.assertIn("| **Penpot on your computer** (default) |", (ROOT / "docs/steps/07-design.md").read_text())
        install = (ROOT / "docs/install.md").read_text()
        for s in ("## Penpot", "3.4 GB", "2.5 GB", "--offline", "penpot.py versions", "newest stable", "docker volume rm pavedline-penpot-db pavedline-penpot-assets"):
            self.assertIn(s, install)
        self.assertNotIn("| Penpot | 2.", install)      # the command shows the versions, so the page cannot be wrong

    def test_penpot_versions_are_kept_current(self):
        renovate = json.loads((ROOT / "renovate.json").read_text())
        manager = [m for m in renovate["customManagers"] if "penpot" in m["managerFilePatterns"][0]]
        self.assertEqual(len(manager), 1)
        found = re.findall(manager[0]["matchStrings"][0].replace("(?<", "(?P<"), (ROOT / "plugins/pavedline/scripts/penpot.py").read_text())
        self.assertEqual(len(found), 4)
        rules = [r for r in renovate["packageRules"] if "plugins/pavedline/scripts/penpot.py" in r.get("matchFileNames", [])]
        self.assertTrue(any(r.get("automerge") is False for r in rules))
        self.assertTrue(any(r.get("enabled") is False and "postgres" in r["matchPackageNames"] for r in rules))
        workflow = (ROOT / ".github/workflows/penpot.yml").read_text()
        for s in ("plugins/pavedline/scripts/penpot.py", "plugins/pavedline/scripts/penpot-connector/**", "scripts/penpot_check.py", "permissions:"):
            self.assertIn(s, workflow)
        self.assertNotIn("secrets.", workflow)

    def test_every_command_in_the_readme_exists(self):
        t = (ROOT / "README.md").read_text()
        table = t.split("## Commands")[1].split("\n## ")[0]
        for name in ("/pavedline:start", "/pavedline-next", "/pavedline:continue", "/pavedline:upgrade",
                     "/pavedline:doctor", "/pavedline:blueprint", "/pavedline:guardrails"):
            self.assertIn("| `%s` |" % name, table)
        for name in set(re.findall(r"`/pavedline:([a-z-]+)`", t)):
            self.assertTrue((ROOT / "plugins/pavedline/skills" / name / "SKILL.md").is_file(), name)
        self.assertIn("const NAME = 'pavedline-next'", (ROOT / "plugins/pavedline/hooks/next.js").read_text())

    def test_readme_privacy_and_install(self):
        t = (ROOT / "README.md").read_text()
        self.assertIn("Pavedline collects nothing. Every answer stays in your own repository.", t)
        self.assertIn("CREDITS.md", t)
        install = (ROOT / "docs/install.md").read_text()
        self.assertIn("/plugin marketplace add Marwan-G/pavedline", install)
        self.assertIn("/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill", install)
        self.assertIn("marketplace line is optional", install)
        for page in ("docs/install.md", "docs/architecture.md", "CONTRIBUTING.md"):   # Figma is a choice, not a dependency
            text = " ".join((ROOT / page).read_text().split())
            for listed in ("`mattpocock-skills`, `figma`", "`product-management`, `figma`", "`product-management` and `figma`"):
                self.assertNotIn(listed, text, page)
            self.assertRegex(text, r"[Ff]igma[^.]*optional|optional[^.]*[Ff]igma", page)
        arch = (ROOT / "docs/architecture.md").read_text()
        self.assertIn("`ui-ux-pro-max` (optional)", arch)
        self.assertNotIn("five dependencies", arch)

    def test_readme_shows_the_strengths(self):
        t = (ROOT / "README.md").read_text()
        for s in ("docs/designed-screens.png", "docs/sessions.md"):
            self.assertIn(s, t)
            self.assertTrue((ROOT / s).is_file(), s)
        for s in ("### What comes with your product", "### How it keeps Claude honest", "### Do not take our word for it"):
            self.assertIn(s, t)
        # what is not in the latest release is marked, also in the first screen
        top = t[:t.index("## Quick start")]
        self.assertEqual(top.count("*(next release)*"), 2)
        self.assertIn("comes with the next release", t)
        # other tools do single parts of this too: never claim to be the only one or the first
        self.assertNotRegex(t, r"(?i)\bthe only (tool|plugin|one)\b|\bthe first (tool|plugin)\b|no other tool")
        sessions = (ROOT / "docs/sessions.md").read_text()
        for s in ("STATE.md", "WAITING.md", "docs/CARRIED.md", "Clear-safe: yes", "/pavedline-next"):
            self.assertIn(s, sessions)

    def test_no_design_tool_is_needed(self):
        t = " ".join((ROOT / "README.md").read_text().split())
        self.assertIn("Prefer Figma, or no design? You choose.", t)
        page = (ROOT / "docs/steps/07-design.md").read_text()
        self.assertIn("You need no account.", page)
        self.assertIn("a paid account with a Full seat", page)       # other paid seats cannot draw
        self.assertIn("**Skip the design**", page)
        self.assertIn("`docs/reviews/07-figma-review.md`", page)     # projects started earlier
        for f in ("docs/steps/06-architecture.md", "docs/what-you-get.md", "docs/roadmap.md", "docs/flow.dot", "docs/faq.md"):
            self.assertNotRegex((ROOT / f).read_text(), r"7 Figma|7 — Figma|step 7: Figma|<B>Figma</B>|07-figma|such as Figma", f)

    def test_third_party_notice(self):
        n = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        self.assertIn("saas-multi-tenant", n)
        self.assertIn("Copyright (c) 2026 Antigravity User", n)


    def test_contributing_headless_and_dependency_notes(self):
        t = (ROOT / "CONTRIBUTING.md").read_text()
        for s in ("silently loads nothing", "--add-dir", "--output-format stream-json --verbose", "no `timeout` command"):
            self.assertIn(s, t, s)

    def test_architecture_counts_match_tree(self):
        t = (ROOT / "docs/architecture.md").read_text()
        plug = ROOT / "plugins/pavedline"
        skills = len([d for d in (plug / "skills").iterdir() if (d / "SKILL.md").is_file()])
        agents = len(list((plug / "agents").glob("*.md")))
        self.assertIn("**%d skills, %d agents, MCP**" % (skills, agents), t)
        dot = (ROOT / "ARCHITECTURE.dot").read_text()
        self.assertIn("Skills (%d)" % skills, dot)
        self.assertIn("Agents (%d)" % agents, dot)

    def test_v04_step_pages(self):
        pages = {
            "docs/steps/integration-wave.md": ("plan-graph", "local-cluster", "tunnel.sh", "stripe listen", "integration wave: done"),
            "docs/steps/12-go-to-production.md": ("go-to-production", "launch_check.py", "promote.py", "NEEDS.md", "integration wave: done", "restore drill"),
            "docs/steps/grow.md": ("content-ops", "seo-foundation", "growth", "GROW DUE", "approval"),
        }
        for rel, needles in pages.items():
            f = ROOT / rel
            self.assertTrue(f.is_file(), rel)
            t = f.read_text()
            for n in needles:
                self.assertIn(n, t, f"{rel}: {n}")
        arch = (ROOT / "docs/architecture.md").read_text()
        for s in ("pavedline-cockpit", "marketing", "growth", "13 hooks", "steps/12-go-to-production.md"):
            self.assertIn(s, arch, s)
        self.assertNotIn("four dependencies", arch)
        self.assertNotIn("eight agents", arch)

    def test_credits_cover_v04_components(self):
        c = (ROOT / "CREDITS.md").read_text()
        for s in ("Barman Cloud", "cert-manager", "SeaweedFS", "Mailpit", "cloudflared", "OpenTofu",
                  "terraform-provider-oci", "terraform-provider-kubernetes", "Stripe CLI", "Svix"):
            self.assertIn(s, c, s)


if __name__ == "__main__":
    unittest.main()
