# Install

The [quick start](../README.md#quick-start) is all most people need. This page explains each line, what Pavedline needs
later, and what to do when something does not work.

Pavedline is a Claude Code plugin. It is not in Claude Code's built-in list: you get it from this GitHub repository,
`Marwan-G/pavedline`, which is also a plugin **marketplace** (a catalogue Claude Code can install plugins from).
Pavedline also needs plugins from Anthropic's official marketplace, which Claude Code already has, and from one more,
so you add two marketplaces once, then install.

You need [Claude Code](https://code.claude.com/docs/en/setup) installed and signed in.

**1. Start Claude Code** in a new, empty folder for your product:

```bash
mkdir my-product && cd my-product
claude
```

**2. Add the marketplaces.** Type each line at the Claude Code prompt (where you chat with Claude, not in your shell),
one at a time:

```
/plugin marketplace add anthropics/knowledge-work-plugins
/plugin marketplace add Marwan-G/pavedline
```

Each name is short for a GitHub repository: `Marwan-G/pavedline` is `github.com/Marwan-G/pavedline`. Claude Code
downloads it and reads its catalogue file, `.claude-plugin/marketplace.json`. The full address works too.

| Marketplace | Why you add it |
|---|---|
| `anthropics/knowledge-work-plugins` | Pavedline's dependency `product-management` |
| `Marwan-G/pavedline` | Pavedline itself |

Pavedline's other dependencies (`superpowers`, `mattpocock-skills`) come from `claude-plugins-official`,
which Claude Code adds the first time you start it.

Optional: `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill`. This marketplace line is optional:
`ui-ux-pro-max` is a step-7 style reference, used only if installed.

**3. Install Pavedline:**

```
/plugin install pavedline@pavedline
```

`pavedline@pavedline` means "the plugin `pavedline` from the marketplace `pavedline`". If Claude Code asks for a scope,
choose user scope. The three dependencies install with it, because their marketplaces are already added. If the
summary says `Run /reload-plugins to apply.`, run `/reload-plugins` (or quit and run `claude` again).

**4. Start:**

```
/pavedline:start
```

**From your shell instead:** the same steps work outside Claude Code with `claude plugin marketplace add <name>` and
`claude plugin install pavedline@pavedline`; the plugin loads the next time you run `claude`. The shell commands do not
add the official marketplace, so on a machine that has never run `claude`, first run
`claude plugin marketplace add anthropics/claude-plugins-official`. (Verified on a clean profile with
`scripts/install_test.sh`.)

**Optional extras:** `claude plugin install marketing@knowledge-work-plugins` for the Grow loop after launch, and
`claude plugin install pavedline-cockpit@pavedline` adds a status pane (needs Claude Code 2.1.287 or newer; nothing in
Pavedline depends on it). For step 12 on OCI you also need OpenTofu or Terraform; the bring-your-own profile needs
neither.

**Optional, Figma:** only if you choose Figma instead of [Penpot](#penpot) at step 7 (a paid account with a Full seat). Then add its
plugin with `/plugin install figma@claude-plugins-official`.

**Optional, current library docs:** Claude reads the docs inside your installed packages first, then each library's own
website. `/plugin install context7@claude-plugins-official` adds [Context7](https://context7.com), one place that covers
many libraries. It is an outside service with its own limits: a free account has 1,000 calls a month.

**If `/pavedline:start` is not found:** a missing dependency stops Pavedline from loading at all. Run
`claude plugin list`, which shows the dependency warning, then add the missing marketplace and install again. If
`claude-plugins-official` is the one missing, add it with `/plugin marketplace add anthropics/claude-plugins-official`. `Plugin "pavedline" not found in marketplace` means your copy of the catalogue is old: run
`/plugin marketplace update pavedline`.

Once Pavedline loads, `/pavedline:doctor` checks every tool and skill Pavedline needs. For anything missing, Pavedline tells you what it will install, why and
the exact command, then installs it; Claude Code asks your permission for each command. It never uses `sudo`, and a
new paid service or account still needs your go first.

## Update Pavedline, and a project you already started

```
/plugin marketplace update pavedline
/reload-plugins
```

Then open your project and type `/pavedline:upgrade`. It works in the middle of a build: your code, decisions, sign-in
provider and current step stay as they are. It first shows what it would do, then adds the new record files, shortens a
`STATE.md` that grew too long (a full copy is kept in `docs/archive/`), and asks before it changes your `CLAUDE.md`. It
is one commit, so `git revert` undoes it. Afterwards `/pavedline:continue` goes on where you stopped.

If your product has the web app, the API and Logto but no browser tests yet, it also offers to add them as one piece of work.

It is for projects started with Pavedline. It does not take over an app that was built without it.

## Penpot

Step 7 draws your screens in [Penpot](https://penpot.app), an open-source design tool. Pavedline sets it up when you choose
it, and only then. It runs in four Docker containers that answer only on your own computer, with a local account.

- **It needs** about 3.4 GB of disk, about 2.5 GB of memory while Claude designs, and Node.js 22.12 or newer. It stops after the step.
- **Fonts:** Google's fonts load by name, from Google. Claude can add any other font from a file or a web address; check its
  licence. `penpot.py up --offline` stops Penpot from asking Google. Penpot's telemetry is off.
- **Versions:** each Pavedline release uses the newest stable Penpot and connector of that day, as exact versions, and an
  update of Pavedline brings the newer ones. `penpot.py versions` shows them, and with `--newest` also what is newer.
- **The connector** between Claude and Penpot is [penpot-tools](https://github.com/juanfran/penpot-tools), open source. It is
  young, and it is not an official Penpot project. Once set up, its tools are there in every Claude Code session on this
  computer. A hook lets them save files only in `docs/design/` of the project.
- **Your data:** passwords and the access token are in `~/.pavedline/penpot`, readable only by you. One Penpot serves all your
  products, each with its own file.
- **Remove it**, with all designs: run `penpot.py down`, then
  `docker volume rm pavedline-penpot-db pavedline-penpot-assets`, `docker network rm pavedline-penpot`, and delete
  `~/.pavedline/penpot`. The four images (`docker image ls`) take most of the disk; remove them if nothing else uses them.

`penpot.py` is in the plugin's `scripts` folder; you can ask Claude to run it.

## Requirements

Asked for **just in time**, never all on day one:

| You need | When | Cost |
|---|---|---|
| GitHub account (+ GHCR) | step 0 | free for public repos; private-repo CI minutes are billed |
| Claude Code | step 0 | your Claude plan or API |
| A Mac or Linux machine, 16 GB memory (32 GB recommended), a container runtime | step 0 | — |
| [Penpot](#penpot) (default; set up for you) | step 7 | free |
| Figma, **Full seat** (optional: only if you choose Figma as your design tool) | step 7 | paid |
| Sign-in: Logto by default (runs in your cluster, no account), or the provider you choose at step 4 (for example Clerk or Supabase) | first auth slice | free, or per provider pricing |
| Apple Developer Program · Google Play Console | before the first mobile build | yearly fee · one-time fee |
| A Kubernetes cluster (OCI profile included, or your own) · domain + Cloudflare · S3-compatible storage | step 12 | your cloud bill |
| Google Search Console · Bing Webmaster Tools | step 12 | free |
