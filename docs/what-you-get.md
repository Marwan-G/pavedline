# What you get

The [README](../README.md#what-you-get) shows the pictures. This page explains the parts.

## The blocks in the pictures

| You see | It is | Why you want it |
|---|---|---|
| **Argo CD** | makes the cluster match Git | every change has an author, a reason and a way back |
| **Helm charts** | one hardened recipe for every app | the same recipe on your machine and in the cloud |
| **PostgreSQL** (CloudNativePG) | the database, inside your cluster | keeps each customer's rows apart, and restores are tested |
| **Logto** | sign-in, inside your cluster | your users' accounts stay with you, with no fee per user |
| **Safety rules** | apps closed to each other unless allowed | one broken app does not open the others |
| **Stand-ins** | pretend email and SMS | test invitations and receipts without sending any |

Kubernetes is the program that runs your apps and restarts them when they fail. The tools you run yourself (Kubernetes,
Argo CD, Helm, PostgreSQL, Logto, Envoy Gateway) are open source. The services around them (GitHub, Cloudflare, your
cloud, the app stores) are accounts of yours, and each is proposed with its cost before it is added.

## What it sets up on your machine

Most agent skill packs only write prompts and code. Pavedline also runs real infrastructure: from the first deploy,
your product runs on a **complete local Kubernetes cluster with GitOps**, the same way it will run in production.
When your project reaches the local cluster, Pavedline creates:

| What | Details |
|---|---|
| **A Kubernetes cluster** | [kind](https://kind.sigs.k8s.io/) v0.33.0, Kubernetes v1.37.0 (node image pinned by digest). Cluster `pavedline-<project>`, kube context `kind-pavedline-<project>` |
| **Argo CD** | Helm chart 10.15.0 in namespace `argocd`. Every deploy goes through Git, as in production |
| **CloudNativePG** | Helm chart 0.29.1 in namespace `cnpg-system`. `verify.sh` brings up a one-instance Postgres to prove it works, then deletes it |
| **Gateway API and Envoy Gateway** | The Gateway API standard CRDs and the Envoy Gateway controller; the shared Gateway answers HTTP on host port 8080 |
| **A local image registry** | Container `kind-registry` on `localhost:5001` |
| **A local git server** | Container `kind-git` (read-only `git daemon`, no host port); Argo CD syncs the apps from it |
| **Ports** | `127.0.0.1:8080` → the shared Gateway (HTTP). Everything binds to loopback only; nothing is exposed to your network |

**What to expect:**
- **It downloads.** The first run pulls a few GB of container images (the Kubernetes node, Argo CD, CloudNativePG,
  Postgres). The whole stack is up in about a minute (56 s on the test Mac, about 1.5 minutes on GitHub's Linux
  runner). If a download fails, the scripts retry it, and re-running `up.sh` reuses whatever is already done.
- **It needs helm 4.2.2 or newer.** helm 4.2.1 has a [known bug](https://github.com/helm/helm/issues/32214) that
  stretches the Argo CD install to about 40 minutes; `up.sh` and `/pavedline:doctor` stop and tell you to upgrade.
- **It asks first.** Missing tools (a container runtime, `kind`, `kubectl`, `helm`) are installed by Pavedline only
  after it tells you what and why, and Claude Code asks your permission for each command. A hook blocks mutating
  cluster commands on any context that is not `kind-pavedline-*`, so your other clusters are safe.
- **It removes cleanly.** `down.sh <project>` deletes the cluster; `down.sh <project> --all` also removes the
  registry container.

**Tested on:**
- **macOS 26 on Apple silicon (arm64) with Colima:** a full `up`, `verify`, `down` run passed on 2026-11-08.
- **Linux arm64 (Ubuntu 24.04):** the same scripts run in CI on every pull request.
- **Linux x86_64:** not tested yet. kind, Argo CD and CloudNativePG all publish amd64 images, so it is expected to
  work; reports are welcome. On Linux, `/pavedline:doctor` points to each tool's official install page.
- **Windows:** not supported (WSL 2 untested).

## What you end up with

When the flow is complete, your product lives in one repository like this. Step 0 creates
the memory files and `docs/`; `apps/`, `services/` and `infra/` arrive at step 6. Step 4 can change
the backend or auth choice, and the tree follows it.

```
your-product/
├── CLAUDE.md · PRODUCT.md · STATE.md · WAITING.md · GLOSSARY.md   memory: any session resumes from files
├── RUN.md · SERVICES.md · LINKS.md          how to run it · every third party · every link used
├── ARCHITECTURE.dot/.svg                    the whole system as a diagram
├── apps/
│   ├── site/        website + blog (Next.js, SEO-gated)
│   ├── web/         web app (Next.js)
│   └── mobile/      iOS + Android (Expo)
├── services/api/    backend (FastAPI) + database migrations
├── packages/        API client generated from OpenAPI · design tokens
├── infra/
│   ├── helm/        hardened base chart, values per environment
│   ├── k8s/         Argo CD watches this: the only way anything reaches a cluster
│   └── profiles/    your cloud, set up at step 12
├── docs/            business · spec · data (ERD) · API · architecture · design · plans · production · growth
├── decisions/       one record per decision, with the reason
└── .github/         CI gates · scanners · Renovate
```

## Traceable from the first slice

Most products add logging after the first incident, when nobody remembers what the code does. Pavedline writes it
down **while it builds**: the API logs structured JSON **events**, every event the code emits has a row in your repository,
and when you choose monitoring at step 12, the list of what to watch is already there.

One line from the API template (wrapped here; on stdout it is a single line):

```json
{"ts": "2026-11-14T18:02:57.123+00:00", "level": "info", "event": "webhook.accepted",
 "message": "webhook accepted", "logger": "app.webhooks",
 "request_id": "9b2e4c7d1f8a4e0b9c3d5a6f7e8b1c2d", "provider": "stripe"}
```

**Every step plays its part:**

| Step | What happens to events |
|---|---|
| **8 Plan** | each slice names the events it adds, next to the tests it proves |
| **9 Build** | the builder emits through `log_event` and adds the rows to `docs/observability/EVENTS.md` in the same pull request; reviewers check names and fields; **CI fails on any event without a row** |
| **10 Deploy** | a `log-event` post-deploy check proves the event really appears in the pods' logs on your local cluster |
| **11 Learn** | anything that was hard to debug in the wave becomes a new event |
| **12 Production** | `EVENTS.md` is the input for choosing log, trace and alert tools; its *Alert later* column says what should page someone |

**Safe by default:**
- **Follow one request end to end.** Every line logged during a request carries the `request_id` the caller sees in
  the `X-Request-ID` header, and the `tenant_id` once the tenant is known.
- **Secrets stay out.** Secret-named fields are redacted, and bearer tokens, passwords in URLs, secret query values,
  SQL parameters and database detail lines are scrubbed from every string and traceback. Query strings never reach
  the access log.
- **Logging never breaks a request.** A field that clashes with a base field is renamed, not refused, and a line
  that cannot be formatted still writes its base fields.
- **No tool chosen too early.** Plain JSON on stdout works with whichever collector you pick at step 12.

## Everything that works today

- **The blueprint:** a local page with both diagrams and all the first choices. It also asks how often you want to be
  asked later: only what matters, or every question.
- **Steps 0–3, discover:** [start](steps/00-start.md) · [market and SEO research](steps/01-market.md) ·
  [grill](steps/02-grill.md) · [spec](steps/03-spec.md).
- **Steps 4–7, design:** [system design](steps/04-system-design.md) · [data and API](steps/05-data-and-api.md) ·
  [architecture](steps/06-architecture.md) · [design](steps/07-design.md).
- **Steps 8–11, deliver on local Kubernetes:** [plan](steps/08-plan.md) · [build with five gates](steps/09-build.md) ·
  [deploy to local](steps/10-deploy.md) · [learn](steps/11-learn.md), with the `nextjs-fastapi` stack pack.
- **Build-time events:** structured JSON logs with secrets scrubbed, a register CI keeps true, and a post-deploy
  check that proves each event shows up. See [traceable from the first slice](#traceable-from-the-first-slice).
- **Production, once:** [the integration wave](steps/integration-wave.md) · [step 12, go to production](steps/12-go-to-production.md)
  (two infra profiles, staging then production, a blocking launch checklist, backups and a restore drill, three alerts) ·
  then [the Grow loop](steps/grow.md).
- **Memory in your repository:** `PRODUCT.md`, `STATE.md`, `WAITING.md`, `GLOSSARY.md` and numbered decision records,
  so a fresh session resumes from files.
- **Thirteen hooks:** block `.env` reads and secrets written into files; block cluster commands outside the local
  `kind-pavedline-*` cluster; block `--no-verify` and force-pushes to the main branch; let the Penpot tools save files only in `docs/design/`; block a `STATE.md` over 60
  lines or with very long lines; warn when `CLAUDE.md` passes 150 lines; warn when a pull request body lacks the gates line; warn when code
  changes under a folder whose `ARCHITECTURE.dot` did not; print the project state and the next command when a session starts; show each agent's name when it starts work; keep the key `STATE.md` lines through compaction; remind Claude to commit uncommitted records when a turn ends, and say when a piece of work is finished; warn when a builder agent's report lacks its status or gates line.
- **`/pavedline:doctor`:** checks the machine and plugins; for anything missing it tells you what it will install and why, then installs it.
- **Local cluster scripts:** a kind cluster with Argo CD, CloudNativePG and a local image registry, with `up`,
  `verify` and `down` scripts. See [environments](environments.md).
- **CI for the factory itself:** tests, secret scan, diagram checks and a full local-cluster smoke test (kind, Argo CD, CloudNativePG, Postgres) on Linux arm64, on every pull request.

Questions: [FAQ](faq.md).
