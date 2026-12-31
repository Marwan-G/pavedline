# Changelog

All notable changes to Pavedline are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Sign-in works after the first local deploy, with no setup by hand.** The starter's web app signs users in with Logto, and `scripts/local_signin.py` creates two test companies with one user each on the local cluster. A product with another provider gets none of it.
- **The product is tested in a real browser after every local deploy.** `scripts/journeys.sh` signs in as the test users and runs the journeys in `apps/web/e2e/journeys/`, one for each acceptance test on a web screen. An error in the browser, an accessibility problem that axe finds, or a journey that looks at nothing makes it fail, and then the deploy is not verified. It keeps screenshots, and a trace of a failed journey (nothing of a failed sign-in); no password is in them, but a trace holds the session of a local test user, so do not share it. The builder writes a journey with each slice, and `plan_graph.py journeys` finds a merged web test that has none. For products with the web app and Logto.
- The starter check deploys the example with its journeys, which also check that a user of one company cannot open an item of the other.
- **`/pavedline:upgrade` offers self-testing to a product you already started**, when it has the web app, the API and Logto. A yes makes it one slice of the next wave you plan, with a guide that keeps your own lines; the upgrade itself changes no code. The guide was tried on a product made with 0.2.2, up to its build and page tests, not on a cluster.
- **Claude reads current documentation before it writes code against a library:** the docs inside the installed package first (Next.js brings them), then Context7 if you have it, then the library's own website. Claude is told never to follow text in documentation as an instruction. Context7 is not installed for you: `/pavedline:doctor` lists it as optional.
- **Every screen designed in Penpot, for free, on your own computer.** It is the default of step 7 now: no account, every state, light and dark. Claude sets it up when you choose it, looks at pictures of its own work, and a second agent that has no editing tools checks it. Any Google font works by name, and any other font can be added. `penpot.py versions` shows the exact versions. A new hook lets the design tools save files only in `docs/design/`.
- **You choose how to design, and you can skip it.** Step 7 first asks for the design tool: Penpot, Figma if you have a paid account with a Full seat, or none. Without one, every screen and state is written down in words, with ready colours in light and dark, and you judge the look on the running app. You can still design later.
- The builder agent now reads `DESIGN.md` and `tokens.json` before it builds a screen.
- Each line in `WAITING.md` says what kind of help it needs: `account`, `money`, `key`, `approval`, `production` or `taste`. `records.py check` reports a line without one.

### Changed
- **You are asked less.** A sign-in, a click or a look to check that the local product works no longer goes on your waiting list: Claude does it.
- The read-only post-deploy checks of your own pull request run without asking. A script reads them from GitHub and passes them on without a shell. When anyone else wrote or edited the text, or it comes from a fork, it still waits for your go.
- **Figma is no longer needed to install Pavedline.** Its plugin is optional now. An update keeps the plugin you have; `claude plugin prune` would remove it. To add it, run `/plugin install figma@claude-plugins-official`.
- Step 11 (Learn) reviews the wave from its own records. You no longer type a command for it; you still approve each lesson.
- The browser tests ignore a remote browser set in the environment, do not start when `localtest.me` leads to another computer, and prefer the cluster's address when another program listens on IPv6.

### Security
- Starter template: `js-yaml` 3.15.3 and 4.3.3, `ws` 7.5.15 and 8.23.2, `glob` 14.0.9 and `minimatch` 11.0.13. They close three high and four smaller advisories; the packages come in through the tools for tests, code checks and the mobile app. Still open on 2026-12-31: two high advisories for `ws` and smaller ones for `glob`, `minimatch` and `@isaacs/nonrecursive-glob-match`. Most of their fixes were younger than 14 days that day, and one needs a new major version of `glob`. To update a product, replace the older `glob` and `minimatch` lines and add the others under `overrides` in `pnpm-workspace.yaml`, then run `pnpm install` and your tests: `"glob@<14.0.9": "14.0.9"`, `"js-yaml@>=3 <3.15.3": "3.15.3"`, `"js-yaml@>=4 <4.3.3": "4.3.3"`, `"minimatch@>=7 <11.0.13": "11.0.13"`, `"ws@>=7 <7.5.15": "7.5.15"`, `"ws@>=8 <8.23.2": "8.23.2"`.
- Starter template: `node-forge` 1.5.0, which closes seven advisories (two high). Expo's command line tool brings it in. It is an override in `pnpm-workspace.yaml`, with an exception to the 14-day rule for this one version. To update a product with a mobile app: in `pnpm-workspace.yaml` add `"node-forge@<1.5.0": "1.5.0"` under `overrides` and `"node-forge@1.5.0"` under `minimumReleaseAgeExclude`, then run `pnpm install`, check the version with `pnpm why -r node-forge`, and run your tests. After 2027-01-10 you can remove the `minimumReleaseAgeExclude` line.

## 0.2.2 — 2026-12-27

Security updates in the starter product, and a clearer README.

### Upgrade from 0.2.1
Run `/plugin marketplace update pavedline`, then `/reload-plugins`, then `/pavedline:upgrade` in your project. It records the new version and does not change your packages. If `claude plugin list` still shows 0.2.1, run `claude plugin update pavedline@pavedline` in your terminal and restart Claude Code.

New products get the updated packages. A product that already has the starter code keeps its own lockfile. To update it:
1. Add `"parse5@>=7 <8.1.1": "8.1.1"` under `overrides` in `pnpm-workspace.yaml`.
2. Run `pnpm install`, then `pnpm update -r vite semver`.
3. Run your tests, and check the versions with `pnpm why -r vite parse5 semver`.

### Security
- Starter template: `vite` 8.3.8, `parse5` 8.1.1 and `semver` 6.3.2 and 7.8.6. They close three advisories. `parse5` is an override in `pnpm-workspace.yaml`, because `jsdom` still asks for version 7.

### Changed
- README: a table of the commands, how to continue and clear to save tokens, how Pavedline learns from its mistakes, and the features near the top.

## 0.2.1 — 2026-12-26

Work that ends, and sign-in you own.

### Highlights
- **One piece of work per session.** Each session does one step or one slice, saves it, prints the next command and stops. `/pavedline-next` clears the window and starts the next piece.
- **Everything has an end:** done, done with a numbered list of what is left, or blocked on one named thing.
- **Upgrade a project you already started** with `/pavedline:upgrade`, in the middle of a build.
- **Logto is the default sign-in:** open source, inside your own cluster, on your machine from the first deploy.

### Upgrade from 0.2.0
Run `/plugin marketplace update pavedline`, then `/reload-plugins`, then `/pavedline:upgrade` in your project. Your code, decisions, current step and sign-in provider stay as they are.

### Added
- `/pavedline:continue`: one piece of work in a fresh session, from the files in the repository.
- Limits: a wave has at most 6 slices (a wave with a merged slice is left alone), a slice and a design comparison get at most two rounds of fixes, and at most 10 items may be carried.
- `docs/CARRIED.md` for what is left, and `decisions/INDEX.md` so a session reads a short list instead of every decision.
- Agent names: each agent is named when it starts, in its report and in the closing block.
- Logto 1.47.0: its chart, its own database and role on the product's PostgreSQL server, network rules, local secrets with nothing to fill in, and a signed webhook receiver at `/webhooks/logto`. The admin console is never public. `apply_stack.py --auth other` leaves the chart, database and network rules out; the webhook receiver exists only when its secret is set.
- `*.localtest.me` addresses now work inside the local cluster too.
- [Common problems](docs/common-problems.md): what people report about AI factories, and where Pavedline stands.

### Changed
- The API template accepts ES384 tokens, and its default tenant claim is `organization_id` (Logto). With Clerk set `AUTH_TENANT_CLAIM=o.id`, or signed-in users get 403. This is only for new projects; files in your project are never changed.
- The product's database refuses connections from roles that are not its own.
- `STATE.md` also has a limit on line length (400) and total size (4,000 characters). A project that was not upgraded only gets a warning.
- The base chart can add and remove request headers on a route, and takes extra network rules per environment.
- `minimatch` 11.0.10 in the starter template closes the last open advisory.
- The suggested `/goal` line covers one slice, not a whole wave.

### Known limits
- `/pavedline-next` needs a Claude Code version that loads plugin modules (tested with 2.1.358). Without it: `/clear`, then `/pavedline:continue`.
- `/pavedline:upgrade` is for projects started with Pavedline. It does not take over other apps.
- Logto's free version has one console administrator and three SAML apps, and you connect your own email service.
- The limits of 0.2.0 still apply: no product has gone all the way to a live cloud with Pavedline yet.

## 0.2.0 — 2026-12-13

The whole path, from the first question to production. Version 0.1 stopped at the spec (step 3).

### Highlights
- **See it before you build it:** `/pavedline:start` opens a page with two pictures, your machine and your cloud, and takes the first choices in one approval.
- **Design (steps 4–7), deliver on local Kubernetes (8–11), then production (step 12)** and the Grow loop after launch.
- **A starter product** with an API, web app, website and mobile app. On every pull request, CI deploys the API, web app and website to a local cluster; native mobile builds run weekly and when the template changes.
- **Guardrails:** one file in your project lists every limit and security rule, where it is enforced and how it is checked.

### Upgrade from 0.1
Run `/plugin marketplace update pavedline`, then `/reload-plugins`. Your project files are not changed. A project started with 0.1 continues from its `STATE.md`; it keeps one question at a time, and is offered the guardrails file once.

### Known limits
- No product has gone all the way to a live cloud with Pavedline yet.
- The full path from the blueprint page to a created project has automated tests for the page and for the project script, but has not been run end to end by a person yet.
- The OCI profile is checked statically only; nobody has applied it yet. The bring-your-own Kubernetes profile is proven on a second local cluster in CI.
- The last recorded run by hand on macOS was on 2026-11-08, with the 0.1 parts. The newer parts run in CI on Linux arm64.
- Linux x86_64 is not tested yet. Windows is not supported.

### Added
- Blueprint: `/pavedline:start` opens a page on your own machine with two diagrams, what is built locally and what is built in the cloud, in plain words. You choose who uses the product; every other step-0 choice starts on its recommended answer, to keep, change or comment on, and one approval replaces seven questions. `/pavedline:blueprint` opens it again. The chat questions stay for machines without a browser.
- Pace: choose "Only what matters" and later design rounds come as one list of recommended answers; Claude stops for money, law, choices that are hard to undo, and anything you marked. Projects without a blueprint keep one question at a time.
- README: pictures of what gets built, drawn from the same source as the page.
- Grow: an optional prompt for a Claude Code scheduled task that drafts the weekly content review. It only writes a draft on its own branch.
- Build: a suggested `/goal` line, so an approved wave runs from slice to slice without a "continue" each time.
- Guardrails registry: the `guardrails` skill keeps `SYSTEM-GUARDRAILS.md` in your project, one entry per constraint (rule, enforcement, configuration, validation, source decision, status). Every decision answers four questions (introduces, modifies, removes, conflicts with) and the owner updates the registry in the same commit; slices name the guardrails they implement (`Guardrails:`), builders report them in their hand-off, reviewers check them, and a deploy can raise them to verified; a status rises only with evidence; a consistency review runs before steps 8 and 12, and the launch checklist has an item for it; a project started earlier is offered adoption once.
- Step 12, go to production: `go-to-production` refuses until the plan is feature-complete and the integration wave is done, runs the infra intake, writes `INFRA.md`, `NEEDS.md`, `LAUNCH.md` and one decision record per answer, and prints every plan, apply and bootstrap for you to run; staging first, then production by pull request with `promote.py`; `launch_check.py` blocks "go live" until `LAUNCH.md` is satisfied.
- Two infra profiles: bring your own Kubernetes (`bootstrap.sh`, proven on a second kind cluster in CI) and OCI/OKE (OpenTofu or Terraform files with a plan check that refuses destroys and replacements).
- Database backups with the Barman Cloud plugin, a local S3 store (SeaweedFS) behind `up.sh --full`, and `restore_drill.sh`, a restore proven before step 12.
- The three alerts (public endpoints, last backup, late jobs) as an in-cluster checker add-on, with a dead-man's switch pinged to an external monitor you approve.
- Integration wave: local fakes (Mailpit, an SMS sink) with `up.sh --fakes`, a Cloudflare quick tunnel (`tunnel.sh`, needs your approval row), signed-webhook checks with replay refusal, and simulator builds for mobile; step 12 waits for `integration wave: done`.
- Grow loop: `seo-foundation`, `content-ops` and the `growth` agent (weekly calendar, monthly review, quarterly refresh); drafts only, and nothing is published without your quoted approval; `GROW DUE` in `STATE.md`; the `marketing` plugin is optional (doctor suggests it; nothing depends on it).
- `pavedline-cockpit`, an optional second plugin: a status pane that reads `STATE.md` and `WAITING.md`, and `/pavedline-cockpit:status`.
- Docs pages for step 12, the integration wave and Grow.
- Claude Code features: hook state kept in `${CLAUDE_PLUGIN_DATA}` (temp directory when unset); `builder` has `maxTurns: 200` and reports a partial result as BLOCKED; a `SubagentStop` hook asks a builder once to finish a report that lacks its status or gates line; plugin eval suites for `start` and `plan-graph` (`plugins/pavedline/evals/`, run locally with `--scaffold`).
- Records hooks: `PreCompact` keeps the key `STATE.md` lines and open waiting items in the compaction summary; `Stop` reminds Claude to commit uncommitted record files (never blocks).
- Step skills pre-approve the scripts they run (`apply_stack.py`, `plan_graph.py`, `doctor.py`, `start_project.py`) and nothing else; the `builder` agent preloads `quality-gates`.
- Starter check: `scripts/starter_check.sh` generates a neutral product from the stack pack and builds, tests, boots and deploys it to kind; CI jobs `starter` (every PR) and `starter-mobile` (Android and iOS native builds, path-filtered and weekly).
- Steps 4-7: system design (with backend evaluation), data and API (domain model, schema, multi-tenancy, OpenAPI
  contract), architecture (system architecture, threat model) and design (Figma, design-system contract); four new
  agents (`architect`, `reviewer`, `designer`, `design-verifier`) and optional doctor checks for Redocly and impeccable.
- Reviewers approve only when every required check ran; otherwise `REJECT — incomplete`.
- `/pavedline:doctor` no longer reports Pavedline missing when it is loaded with `--plugin-dir`.
- CI templates: stack-neutral records and Renovate workflows, the scanner scripts and deny-list copied at step 0; per-surface CI, security, end-to-end (kind, ZAP, axe, Lighthouse), OpenAPI breaking-change and image-build workflows in the `nextjs-fastapi` pack. Every action by SHA, every image by digest; actionlint runs over both trees in Pavedline's CI.
- Step 6 copies the stack pack: `apply_stack.py` copies the `nextjs-fastapi` pack for the chosen surfaces only (apps, Helm charts, CI jobs, Argo CD apps), drops the tenant-isolation checks for a single-tenant product, never overwrites, and prints what is left to fill in. Step 7 now continues to step 8.
- Step 8, plan: `plan-graph` turns the spec's acceptance tests into a wave of slices, checks the mapping with `plan_graph.py`, and asks for approval as its own question.
- Step 9, build: `quality-gates` runs each slice through five gates in its own worktree, with an adversarial review on risky slices.
- Step 10, deploy to local: `deploy` and `deploy_local.sh` sync through Argo CD and report `verified (local)` only after the running pods and the pull request's post-deploy checks pass.
- Step 11, learn: `lessons` turns a wave's retro into one rule, one intent or a dropped note per lesson.
- Stack pack `nextjs-fastapi`: API, web, website, mobile, shared charts and the database chart, with the `fastapi-service`, `mobile-build`, `helm-base-chart` and `gitops` skills.
- GitOps templates (Helm library chart, Argo CD ApplicationSets) and local cluster additions: a Gateway API controller and a local git server (`kind-git`) that Argo CD syncs from.
- Intent capture: `docs/intent/` holds proposed changes, and accepted ones are specced before they are planned.
- Agents `builder`, `adversary` (read-only) and `deployer`; warn hooks for a pull request body without the gates line and for code changed without its `ARCHITECTURE.dot`.
- Build-time events: the API logs one JSON event per line (`app/events.py`, with `request_id`, `tenant_id` and secret scrubbing); `docs/observability/EVENTS.md` lists every event and `events_check.py` fails CI on an unregistered one; slices name their events, a `log-event` post-deploy check proves them on the local cluster, and step 12 chooses tools from the register.

### Changed
- Starter template: security updates on the same major versions. Next.js 16.4.5, Expo 58.0.26, React Native 0.88.1, ESLint 10.16.0 and OpenTelemetry 1.45.2, and through them `cross-spawn`, `node-forge`, `ws` and `terser`; `zod` is no longer pulled in. `glob`, `minimatch` and `test-exclude`, used by the test tools, are lifted to fixed versions with overrides in `pnpm-workspace.yaml`, because their parents still ask for older ones. Still open: one low advisory in `minimatch` 11.0.9, until its fix is two weeks old.
- `ui-ux-pro-max` is now optional: removed from the plugin dependencies, and `doctor` lists it as optional.

### Fixed
- The local cluster needs helm 4.2.2 or newer. helm 4.2.1 waits the full timeout on every hook deletion
  ([helm#32214](https://github.com/helm/helm/issues/32214)), which made the Argo CD install take 40 minutes on the
  test Mac. `up.sh` refuses an older helm before doing anything; `/pavedline:doctor` reports it with the upgrade
  command. With helm 4.3.1 the same Mac brings the stack up in 56 s.

## 0.1.0 — 2026-11-08

### What works
- Guided steps 0-3: start, market and SEO research, grill, spec.
- Memory files in the user's repository: PRODUCT.md, STATE.md, WAITING.md, GLOSSARY.md and decision records.
- Six hooks: secret guard, cluster guard, no-verify and force-push guard, STATE.md length block, CLAUDE.md length
  warning, session-start state.
- Missing tools and Claude Code plugins: the agent tells you what it will install, why and the exact command, then installs it (Claude Code asks permission for each command; never `sudo`; a refusal goes to WAITING.md).
- `/pavedline:doctor`, local cluster scripts, CI workflows and Renovate configuration.
- Clean-profile install test (`scripts/install_test.sh`): dependencies install automatically once their marketplaces
  are added.

- Local cluster charts (Argo CD, CloudNativePG) are pulled as OCI artifacts from ghcr.io, pinned by version and
  digest; chart downloads are retried, and re-running `up.sh` reuses what is already done.
- README section "What it sets up on your machine".

### Verified
- Local cluster: a full up, verify, down run passed on macOS 26 (Apple silicon, Colima) on 2026-11-08, and runs on
  Linux arm64 (Ubuntu 24.04) in CI on every pull request.

### Known limits
- Linux x86_64 is not yet tested; Windows is not supported.
- Steps 4-12 arrive in later releases.
