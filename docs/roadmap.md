# Roadmap

| Release | What works | State |
|---|---|---|
| **v0.1** | steps 0–3 · memory files and hooks · `doctor` · local Kubernetes cluster (kind + ArgoCD + CNPG) · CI for the factory itself | released |
| **v0.2** | steps 4–12: design, build with five gates, the starter product, deploy to local, production, then the Grow loop · the blueprint page · guardrails · the optional cockpit pane | released |
| **v0.2.1** | work that ends: one piece per session, `/pavedline-next`, limits on waves and fixes · agent names · upgrade of a started project · Logto as the default sign-in | released |
| **v0.2.2** | security updates in the starter product · a README that lists the commands and shows how to continue and save tokens | released |
| **next release** | sign-in that works after the first local deploy · browser tests of your features after every local deploy, also for products already started · fewer questions · code from current documentation | being built |
| **after it** | design in Penpot, open source, on your own computer; Figma for those who have a paid account | planned |
| **v1.0** | a real product built with Pavedline has completed every step and runs in a live cloud | the goal |

## The flow

| | Steps | You get |
|---|---|---|
| **Discover** | 0 Start · 1 Market + SEO · 2 Grill · 3 Spec | your product statement and first decisions, a competitor and pricing brief, an SEO strategy, a glossary, a spec with acceptance tests |
| **Design** | 4 System design · 5 Data + API · 6 Architecture · 7 Design (in Figma, or skipped) | answers to every must-ask question (backend, auth, security, jobs, notifications, payments, regions), schema and ERD, OpenAPI, diagrams, every screen in every state |
| **Deliver** | 8 Plan · 9 Build · 10 Deploy to local · 11 Learn | waves of tested, reviewed slices running on a real cluster on your machine |
| **Production** | 12 Go to production | cloud staging, then production, verified, behind a launch checklist. Asked once, when everything works |

How Pavedline itself is built and checked: [architecture](architecture.md).

## Is this waterfall?

No. Steps 0–7 decide the **expensive** things once, before code makes them costly to change: tenancy, data, auth,
architecture, design. After that, work ships in **small waves** of slices, each tested, reviewed and running on
Kubernetes. Any earlier step can be reopened with a recorded decision. A small fix takes the light path straight to
build.
