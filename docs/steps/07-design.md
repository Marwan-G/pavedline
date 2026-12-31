# Step 7: Design

Starts when `STATE.md` says `STEP: 7` and you type `/pavedline-next`. Skill: `design-system-contract`. Agents: `designer` (the only one that writes to a design tool) and `design-verifier` (blind gate).

## What it is for

Deciding every screen once, in the vocabulary of your records: the same names in design and code, every screen in every state, before any slice is built.

## Before you start

You need no account. The first question is how you want to design:

| Choice | You get |
|---|---|
| **Penpot on your computer** (default) | every screen drawn before it is built, in every state, in light and dark. Free and open source, no account. [What it needs](../install.md#penpot) |
| **Figma** | every screen drawn before it is built. Needs a paid account with a Full seat, and Figma's plugin: `/plugin install figma@claude-plugins-official` |
| **Skip the design** | colours, type and components, and every screen described in words. You judge the look on the running app |

You can change the answer later: tell Claude "run step 7 again, with a design" between two pieces of work. It lists what the new design makes out of date, and your project stays at the step it had reached. If you choose Figma and the login is missing, the step stops and adds it to `WAITING.md`; without a Full seat it offers to skip instead. Code Connect mapping may need an Organization or Enterprise plan; if Figma refuses it, the step writes a name table and says so.

With Penpot, Claude prints an address where you can open the design and change it by hand. A change you make while Claude works is kept: its next write to that layer is refused until it has read your change. Penpot stops after the step, and your designs stay.

Screenshots you put in `docs/business/references/` are used as references, never copied.

## What you will be asked

Only what is undecided, one area at a time with options and a recommended default: the design tool, style direction, tokens and themes, type and spacing, components, surfaces and navigation, flows, accessibility targets and the naming rule. "Default" is a valid answer. When you skip the design, the other questions come as one list with one approval. A new Figma file is private and is asked before it is created.

## Output files

`docs/design/DESIGN.md`, `docs/design/tokens.json` (light and dark), one decision per answer, and the gate's verdict in `docs/reviews/07-design-review.md` (`docs/reviews/07-figma-review.md` in a project started earlier). With Penpot also a picture of each screen in `docs/design/screens/` and a backup of the design, `docs/design/design.penpot` (up to 20 MB; a larger one stays outside the product). With Figma also the private file, with its links in `DESIGN.md`, and Code Connect mappings or the name table.

## Checks and gate

Every screen of every surface in every state, the tenant-lifecycle and "please update" screens, accessibility targets, and tokens with the same names in light and dark. Then a blind `design-verifier` must return `DESIGN VERDICT: APPROVE`; a `REJECT` means rework and re-check.

## Who approves

The design-verifier first. When screens were drawn, then you approve the visual: the verifier never does. When the design was skipped, one line in `WAITING.md` asks how the first screens look to you, after the first deploy that has any.

## Re-entry

A changed answer is a new decision that supersedes the old one and lists the outputs it makes stale; they stay in `STATE.md ▶ STALE` until updated.

## Hand-off

`STATE.md` is set to `STEP: 8 — Plan`.

Next: step 8 plans the first wave (`plan-graph`; see [08-plan.md](08-plan.md)).
