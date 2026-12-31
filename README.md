# Pavedline

## Build your SaaS from scratch to production, inside Claude Code

Bring an idea. Pavedline researches the market, writes the spec, draws the screens, builds the product with tests and
independent reviews, and runs it on a real Kubernetes stack **on your own laptop**. Then the same setup goes to your cloud.

[![CI](https://github.com/Marwan-G/pavedline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Marwan-G/pavedline/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-35703A)](LICENSE)

<p align="center"><img src="docs/blueprint-page.png" alt="The Pavedline blueprint page: a diagram of everything that will be built, with the user's choices beside it and one button to approve" width="100%"></p>

- **The real thing from day one.** Kubernetes, Argo CD, PostgreSQL and your own sign-in run on your laptop, with no cloud bill.
- **Screens drawn before they are built,** for free, on your own computer. *(next release)*
- **It clicks through your app for you.** After each local deploy, a real browser signs in and tests your web features. *(next release)*
- **Your customers' data stays apart,** enforced by the database and tested.
- **The agent that writes the code never approves it.** The ones that review and attack it cannot change a file.

## Quick start

You need [Claude Code](https://code.claude.com/docs/en/setup) and a Mac or Linux computer with 16 GB of memory. If
other tools are missing, Pavedline helps you install them. Paste this in your terminal:

```bash
mkdir my-product && cd my-product

claude plugin marketplace add anthropics/claude-plugins-official
claude plugin marketplace add anthropics/knowledge-work-plugins
claude plugin marketplace add Marwan-G/pavedline
claude plugin install pavedline@pavedline

claude
```

Then type:

```
/pavedline:start
```

The page above opens on your computer. Select any block to see what it is and why it is there, keep or change the
choices, and approve. Until you do, nothing more is installed.

It is free and open source. Pavedline collects nothing. Every answer stays in your own repository.
[Install help](docs/install.md) · [Upgrade a project you already started](docs/install.md#update-pavedline-and-a-project-you-already-started)

## New: it designs and tests your product itself

This part is on `main` and comes with the next release.

<p align="center"><img src="docs/designed-screens.png" alt="Screens Claude drew in Penpot for a made-up product: a list of loans on desktop, a form with an error and the same list on a phone, and six states of one screen in dark mode" width="100%"></p>

*Drawn by our design agent in a trial, for a made-up product: 3 screens in 6 states, for phone and desktop, in 16 minutes.*

- **Every screen designed, for free.** Claude draws your screens in [Penpot](https://github.com/penpot/penpot), open source, on your
  own computer: every state, light and dark, any font you may use. You can change them by hand, and what you change while Claude works is kept.
  A second agent checks each screen against your spec. In our trial we planted two mistakes, an invented price and a missing
  error screen. It found both. Prefer Figma, or no design? You choose.
- **Stop clicking through your own app.** Claude writes a browser test together with each feature. After every local
  deploy, a real browser signs in and runs them all. If a tested feature breaks, or its screen has a
  browser error or a common accessibility problem, the deploy is not verified, and for a failed feature test a screenshot shows where.
- **Sign-in that already works.** Two test companies are waiting at your first local deploy, each with its own user, so you
  see your product as two different customers. No account to open, no keys to copy.
- **It asks you less.** Your list keeps only what needs you: accounts, money, keys, approvals, going live and taste.
- **Code from current documentation:** Claude is told to read the docs of your installed version before it writes
  code. [Context7](docs/install.md) is optional.

The browser tests and the sign-in need the starter's API, web app and Logto, the default. Already building?
`/pavedline:upgrade` offers them as one piece of work.

## What makes it different

Each kind of tool is good at something. This is where Pavedline fits:

| | App builder in the browser | Method or spec kit | SaaS starter kit | **Pavedline** |
|---|---|---|---|---|
| **Starts from** | a prompt | your idea or spec | a codebase | an idea: market, spec, design, threats, then code |
| **Your product runs** | mostly in their cloud; you can take the code out | wherever you set it up | wherever you deploy it | on Kubernetes on your laptop, with the same charts made for your own cloud |
| **Best for** | something live today | a better way of working in any code | skipping the first weeks of code | a product with many customers that you will run for years |

<sub>Our reading of the public pages of such tools on 2026-12-31. There are exceptions, and several do single parts of this too, such as browser tests or security checks. What we care about is the whole road in one place, open source, on your own machine.</sub>

### What comes with your product

| | |
|---|---|
| **One repository, every surface** | website with a blog, web app, API, and an iOS and Android app to build on |
| **Customers kept apart** | PostgreSQL row-level security. One check reads the migrated database for holes. Another fails when an API route has no test that tries to read another customer's data, and no written reason to skip it |
| **Sign-in you own** | [Logto](https://github.com/logto-io/logto), open source, inside your own cluster, with no fee per user |
| **Hardened apps** | no root, read-only files, and network traffic closed unless allowed, from the first deploy |
| **Security scanners in CI** | your code, packages, images and charts are scanned, leaked secrets are searched for, and the running app is probed |
| **Safer packages** | a package version younger than 14 days is not installed, apart from named security fixes |
| **The hard plumbing** | signed webhooks with replay protection, safe retries, one error format, and a typed client made from your API contract |
| **Backups you can trust** | a practice run writes a marker, backs up, restores into a new database and looks for the marker |
| **Found by search engines** | CI fails when the website's SEO or accessibility score falls below 90; test sites stay out of search |
| **It continues after launch** | a content calendar, blog drafts you approve, and a monthly search review |
| **No lock-in** | plain code in your repository; charts for your own Kubernetes or Oracle Cloud |

### How it keeps Claude honest

- **Five gates on every slice:** tests first, blind code review, security review, verification, merge. Risky code also gets an attacker.
- **Reviewers with no hands.** The review and attack agents can only read. They have no tool to write, run or browse.
- **"Deployed" is checked, not believed.** The exact image in every pod, no restarts, and real answers through the front door.
  If not, you get the reason, and the command to go back when there is an earlier deploy.
- **Guards on Claude itself.** Hooks block common commands that open `.env` files, force-push to `main`, run `terraform apply`, or
  change a cluster that is not local. A safety net, not a sandbox.
- **Attacks are planned for.** Each threat gets a fix, a place where it is enforced and a check, before building starts.
- **Going live has a list.** 11 points, such as a restore tested in the cloud. Each needs a tick, or an exception you accepted in writing.

### Do not take our word for it

On every pull request, [our public CI](https://github.com/Marwan-G/pavedline/actions/workflows/ci.yml) makes a new product from the
starter, builds and tests it, and deploys it to Kubernetes, where a real browser signs in *(next release)*.
[A longer run](https://github.com/Marwan-G/pavedline/actions/workflows/starter-full.yml) uses three database copies, restores their backup into a new
database, and sets off all three alerts. Lines from two real runs:

```
PASS  api-rls-check (0s)          PASS  cluster-deploy (166s)
PASS  unit-playwright-axe (22s)   PASS  full-restore-drill (227s)
PASS  static-helm-checkov (19s)   PASS  full-alerts (41s)
```

## It learns from its mistakes

After every wave, a small batch of features, Pavedline looks back at what went right and what went wrong. Then it turns
each lesson into something that lasts:

| What happened | What it becomes |
|---|---|
| a mistake that can happen again | a **rule in your project**, written in one place; when a machine can catch it, an automatic check |
| a problem that was hard to find | a new **log event**, so next time you see it |
| an idea for the product or the process | a **proposal** that waits for your decision |
| not worth keeping | dropped, with the reason written down |

You approve every one. The rules are plain files in your repository. [How it works](docs/steps/11-learn.md).

## Commands

Day to day you need two commands: **`/pavedline:start`** once, then **`/pavedline-next`** after each finished piece.

| Type this | When | What happens |
|---|---|---|
| `/pavedline:start` | once, in an empty folder | the blueprint page opens; you approve, and the project begins |
| `/pavedline-next` | each time a piece is finished | clears the window and starts the next piece; your work is already saved in Git |
| `/pavedline:continue` | next morning, or next month | reads your repository and goes on where you stopped |
| `/pavedline:upgrade` | after updating Pavedline | brings a project you already started up to date, between two pieces of work |
| `/pavedline:doctor` | something is missing or broken | finds missing tools, explains each one, and installs them |
| `/pavedline:blueprint` | you want to see the plan again | opens the picture of what will be built, on your laptop and in the cloud |
| `/pavedline:guardrails` | before a big change | checks that your security rules and limits still agree with each other |

You never need to remember what comes next: every session ends by printing the next command. If your
Claude Code does not know `/pavedline-next` yet, type `/clear`, then `/pavedline:continue`.

**Save tokens: continue, clear, continue.** Pavedline keeps its memory in your repository, not in the chat. When a session
ends with `Clear-safe: yes`, type `/pavedline-next`: the next piece starts in a small, fresh window. You can close the
computer in the middle, too. [When to clear, and what is saved](docs/sessions.md).

## Why Pavedline exists

AI can write an app in an afternoon. Then come the real questions. Where does it run? Can one customer see another
customer's data? What happens when the database dies, and who finds out? That is where many AI-built products stop.

> "Vibe coding is great for a PoC but we usually do a full rewrite until it's production ready."
> — [Hacker News, 2026](https://news.ycombinator.com/item?id=47169540)

There are excellent skills and agents for Claude Code, and Pavedline builds on some of them. What was missing is the
road between them, from the first idea to a product people pay for. It comes from running a real production platform.

## What we believe

- **Production starts on day one, on your laptop.** Your first cloud bill comes after the product works.
- **Git is the way in.** Every app version that reaches a cluster comes from a commit, with an author, a reason and a way back.
- **Every limit is written down.** One file lists each security rule, limit and timeout, and where it is enforced. Reviewers reject a change that breaks one.
- **Know what to watch before launch.** Code logs events as it is written, and CI fails when an event is not documented.
- **A backup counts once it has been restored.** Practising it is part of the launch list.
- **Every session ends.** One step or one slice, then a fresh window. What is left is a numbered list, not a feeling.
- **You decide, once.** Claude recommends and you approve: only what matters, or every question. You choose on the first page.

The stack is an opinion too: FastAPI, PostgreSQL, Next.js, Expo, Logto, Kubernetes and Argo CD. All open source. You can
choose another sign-in provider or backend, but only FastAPI comes with a ready-made starter.

## What you get

**On your laptop: the complete stack, free.** Your code travels the road, from Git to Argo CD to Helm. One command
removes it all.

<p align="center"><img src="docs/blueprint-local.svg" alt="On your machine: code travels from your repository through a local Git server and Argo CD, using Helm charts, into a local Kubernetes cluster that runs the website, web app, API and background jobs, with PostgreSQL, backup practice and stand-ins for email and SMS" width="100%"></p>

**In your cloud: the same shape.** Staging first, then production. You choose the cloud last, when the product works.

<p align="center"><img src="docs/blueprint-cloud.svg" alt="In the cloud: GitHub checks every change, Argo CD deploys the main branch with the same Helm charts, customers arrive through Cloudflare and a private tunnel, and PostgreSQL runs three copies with daily backups, a secrets vault and alerts" width="100%"></p>

What each block does, and what your repository looks like: [what you get](docs/what-you-get.md).

## The road

<p align="center"><img src="docs/flow.svg" alt="The Pavedline flow in four bands: Discover (steps 0-3), Design (4-7), Deliver on local Kubernetes with GitOps (8-11, repeated per wave), then Production once (integration wave, step 12, launch, grow). You approve each step." width="100%"></p>

The expensive decisions come first, then small pieces of working product, each one tested, reviewed and running on your
laptop. Every step has its own page: [start here](docs/steps/00-start.md).

## Is it for you?

**Yes,** if you have shipped software before and you are building a real product that many customers will pay for. You
can read a pull request, and you want to make the decisions yourself.

**No,** if you want a landing page by tonight, an app from one prompt, or an agent that merges code nobody has read.
Other tools do that well. Windows is not supported yet, and Linux is tested on ARM only.

## Where it stands

The latest release is **v0.2.2**: every step from the first question to production. No product has gone all the way to a
live cloud with it yet, and we say so in the [known limits](CHANGELOG.md). Be one of the first, and
[tell us what breaks](https://github.com/Marwan-G/pavedline/issues/new/choose).

## Read more

| | |
|---|---|
| [Install](docs/install.md) | each command explained, requirements, problems and fixes |
| [What you get](docs/what-you-get.md) | the local stack in detail, your repository, events and logs |
| [Sessions and tokens](docs/sessions.md) | when to clear, what is saved, how to continue |
| [The steps](docs/steps/00-start.md) | what each step asks, writes and hands over |
| [Roadmap](docs/roadmap.md) | what is released and what comes next |
| [FAQ](docs/faq.md) | cost, teams, safety, data |
| [Common problems](docs/common-problems.md) | what people dislike about AI factories, and where we stand |
| [How Pavedline is built](docs/architecture.md) | skills, agents, hooks, and the checks on every change |
| [Contributing](CONTRIBUTING.md) | issues and pull requests are welcome |

## Who's behind this

**Marwan Ghubein**: DevOps, DevSecOps, AI platform engineering and AI architecture.
[LinkedIn](https://www.linkedin.com/in/marwan-ghubein/)

Pavedline stands on the work of others: [superpowers](https://github.com/obra/superpowers) (Jesse Vincent),
[skills](https://github.com/mattpocock/skills) (Matt Pocock),
[knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) (Anthropic) and
[more](CREDITS.md).

[MIT licence](LICENSE).
