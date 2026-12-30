# Pavedline

## Build your SaaS from scratch to production, inside Claude Code

Bring an idea. Get a website, a blog, a web app, an API and a mobile app, with a real Kubernetes stack running **on your
own laptop**. Then send the same setup to your cloud.

[![CI](https://github.com/Marwan-G/pavedline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Marwan-G/pavedline/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-35703A)](LICENSE)

<p align="center"><img src="docs/blueprint-page.png" alt="The Pavedline blueprint page: a diagram of everything that will be built, with the user's choices beside it and one button to approve" width="100%"></p>

## Quick start

You need [Claude Code](https://code.claude.com/docs/en/setup) and a Mac or Linux computer with 16 GB of memory. If
other tools are missing, Pavedline offers to install them. Paste this in your terminal:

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

Already started with an older version? [Upgrade your project](docs/install.md#update-pavedline-and-a-project-you-already-started). Not working? [Install help](docs/install.md).

It is free and open source. Pavedline collects nothing. Every answer stays in your own repository.

## Coming in the next release: a product that tests itself

- **Stop clicking through your own app.** Claude writes a browser test together with each feature. After every
  local deploy, a real browser signs in and runs them all. If a tested feature stops working, or its screen has a
  browser error or a common accessibility problem, the deploy is not verified, and a screenshot shows where it failed.
- **Sign-in that already works.** Two test companies are waiting at your first local deploy, each with its own user, so
  you can try your features as two different customers. No account to open, no keys to copy.
- **It asks you less.** Signing in, clicking and looking at your local app is Claude's work now. Your list keeps only what
  needs you: accounts, money, keys, approvals, going live and taste.
- **No design tool to buy.** Every screen is described before it is built, and you judge the look on the running app.
  With a paid Figma account with a Full seat, you can see every screen drawn first.
- **Code from current documentation:** the docs of your installed version first. [Context7](docs/install.md) is optional.

The first two need the starter's API, web app and Logto, the default. Already building? `/pavedline:upgrade` offers them as
one piece of work. **Planned next:** draw your screens for free in [Penpot](https://github.com/penpot/penpot), on your computer.

## What makes it different

| | |
|---|---|
| **One starter, every screen** | website with a blog, web app, API, and an iOS and Android app, in one repository |
| **Real Kubernetes, zero cloud bill** | Argo CD, Helm and PostgreSQL on your laptop; the base stack is up in about a minute after the downloads |
| **Many customers from day one** | PostgreSQL keeps each customer's rows apart, and a test tries to break in |
| **Sign-in you own** | [Logto](https://github.com/logto-io/logto), open source, runs inside your own cluster |
| **Five gates on every slice** | tests first, blind code review, security review, verification, merge; risky code also gets an attacker |
| **Research before code** | competitors, pricing, market size and search keywords, with sources, before the first line is written |
| **Attacks are planned for** | a list of threats and how to stop each one, reviewed before building starts |
| **Every screen planned first** | with its empty, loading and error states and colours for light and dark; drawn in Figma if you want that |
| **Guards on Claude itself** | hooks block common commands that open `.env` files, force-push to `main`, or change a cluster that is not local; a safety net, not a sandbox |
| **Nine specialist agents** | architect, builder, reviewer, adversary and more; you see each name as it starts |
| **It continues after launch** | a content calendar, blog drafts you approve, and a monthly search review |
| **No lock-in** | plain code in your repository; the same charts are made for your own Kubernetes or Oracle Cloud |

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

## Continue, clear, continue: how you save tokens

Claude Code sends the conversation again with every message. The longer the chat, the more each message uses (repeated
text is cheaper, but it still counts), and the easier it is for a detail to get lost. So Pavedline keeps its memory
**in your repository, not in the chat**, and you start each piece of work in a freshly cleared window.

```
/pavedline:continue  →  one piece of work  →  saved in Git  →  /pavedline-next  →  the next piece
                                                               (clears, then continues)
```

**When do I clear?** Look at the last lines of the session. They tell you:

| You see | Do this |
|---|---|
| `Clear-safe: yes` | type `/pavedline-next`; it clears the window and continues for you. If the result is `BLOCKED`, first do what it waits for |
| `Clear-safe: no` and a reason | stay in this window and finish that first |
| nothing yet, the piece is still going | do not clear; let it finish and save |
| you closed the computer in the middle | open Claude Code in the project and type `/pavedline:continue`; it looks for unfinished work first |

**What is saved, and why a new session starts small:**

- `STATE.md` holds where you are and what comes next. A check stops Claude from growing it past 60 lines.
- `decisions/INDEX.md` has one line per decision. Claude opens a full decision only when the work needs it.
- `WAITING.md` lists what only you can do. `docs/CARRIED.md` keeps what is still open, so nothing is quietly dropped.
- Your code, tests and plans are in Git, as always. Clearing the window deletes none of it.

## Why Pavedline exists

AI can write an app in an afternoon. Then come the real questions. Where does it run? Can one customer see another
customer's data? What happens when the database dies, and who finds out? That is where AI-built products stop.

> "Vibe coding is great for a PoC but we usually do a full rewrite until it's production ready."
> — [Hacker News, 2026](https://news.ycombinator.com/item?id=47169540)

There are excellent skills and agents for Claude Code, and Pavedline builds on some of them. What was missing is the
road between them, from the first idea to a product people pay for. It comes from running a real production platform.

## What we believe

Pavedline has opinions, so you do not start from a blank page. These are the ones we defend.

**Production starts on day one, on your laptop.**
Kubernetes, Argo CD, Helm and PostgreSQL run on your computer from the first deploy. Once the downloads are done, the
base stack is up in about a minute. Your first cloud bill comes after the product works.

**Git is the only door.**
Once a cluster is set up, your apps reach it only through Git. Every change has an author, a reason and a way back.

**Every limit is written down.**
One guardrails file lists each security rule, limit and timeout, where it is enforced, and the test that proves it. A
change that breaks a guardrail is rejected.

**Monitoring starts with the first feature.**
Code logs events as it is written. CI fails when an event is not documented, and the deploy checks that a new event
really shows up. At launch you already know what to watch.

**The database keeps customers apart.**
PostgreSQL itself refuses to show one customer's rows to another, and a test tries to get in before API code can merge.

**Nobody reviews their own work.**
The agent that writes the code never approves it. A second agent sees only the code. On risky changes, a third attacks it.

**A backup counts once it has been restored.**
Restoring is practised before launch, and the launch checklist blocks "go live" until it has passed.

**Every session ends.**
One step or one slice, then a fresh window. What is left is a numbered list, not a feeling. Decisions and next steps
live in your repository, so you can close the session and continue next week.

**You decide, once.**
Claude recommends and you approve. Answer only what matters, or every question: your choice on the first page.

The stack is an opinion too: FastAPI, PostgreSQL, Next.js, Expo, Logto for sign-in, Kubernetes and Argo CD. All open
source. You can choose another sign-in provider or backend, but only FastAPI comes with a ready-made starter.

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
Other tools do that well. Windows is not supported yet.

## Where it stands

The latest release is **v0.2.2**: every step from the first question to production. On every pull request, CI builds a
starter product and deploys its API, web app and website to local Kubernetes. For the next release, a real browser also
signs in there and tests an example feature. No product has gone all the way to a live cloud with it yet, and we say so
in the [known limits](CHANGELOG.md). Be one of the first, and [tell us what breaks](https://github.com/Marwan-G/pavedline/issues/new/choose).

## Read more

| | |
|---|---|
| [Install](docs/install.md) | each command explained, requirements, problems and fixes |
| [What you get](docs/what-you-get.md) | the local stack in detail, your repository, events and logs |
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
