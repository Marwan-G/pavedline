---
name: design-system-contract
description: Step 7 of Pavedline. Asks which design tool to use (or to skip the design), then records the design system and every screen in docs/design/DESIGN.md and docs/design/tokens.json - tokens in light and dark, type, spacing, components named exactly as in code, the main flows, one frame set per surface, every screen in every state, the tenant-lifecycle and release screens, accessibility annotations. Then the blind design-verifier gate and the founder's visual approval. Use while STATE.md says STEP 7, or when the founder asks to run step 7 again.
---

# design-system-contract

Step 7: the contract between the design and the code. Outputs: `docs/design/DESIGN.md`, `docs/design/tokens.json`, the design file (private) if a tool is used, the gate verdict in `docs/reviews/07-design-review.md`, and one decision per answered question (after a skipped design two: the tool, and all the rest). Create `docs/design/` and `docs/reviews/` when missing. All design work goes to the plugin's `designer` agent (subagent type `pavedline:designer`, never a general-purpose agent) with a self-contained prompt (files to read, the design tool and its reference file, what to build, report format); the `designer` is the only agent that writes to a design tool. In this step the `designer` does what the shared rules give to the `architect`. Run it in the foreground and never schedule a wake-up or wait on a background timer: a non-interactive session ends or stalls while it waits. Vendor and version facts go to the `researcher` agent (subagent type `pavedline:researcher`).

Follow the shared step rules in `${CLAUDE_PLUGIN_ROOT}/skills/state/references/step-rules.md`.

## 0. The design tool, first

Area 1: read the records of section 1, then ask this before any other question. The decision holds exactly one line of these, and later steps read it:

| Line | Then read, and follow over this file where they differ |
|---|---|
| `Design tool: penpot` | `${CLAUDE_SKILL_DIR}/references/penpot.md`; its script: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/penpot.py` |
| `Design tool: figma` | `${CLAUDE_SKILL_DIR}/references/figma.md` |
| `Design tool: skipped` | `${CLAUDE_SKILL_DIR}/references/skip.md`; no tool is opened and no screen is drawn |

**A project started earlier,** with `STEP: 7 — Figma` or a decision on "Figma account and file": with a Figma file, record `Design tool: figma` and go on, do not ask, unless the founder asks to change the design tool; with no file yet, ask area 1. If `docs/reviews/07-figma-review.md` exists, resume from its findings and keep writing there.

## 1. Read first, in order

After the records of the shared rules: `docs/spec/SPEC.md`, `docs/architecture/SYSTEM-DESIGN.md`, `TENANCY-LIFECYCLE.md`, `DEPLOYMENT.md`, `docs/data/DOMAIN.md` and `SCHEMA.md`, `docs/api/openapi.yaml`, any existing `docs/design/`, and the screenshots in `docs/business/references/` if present (optional; a missing folder is not an error): style and layout references for the `designer`, never copied. Surfaces come from decision 0005 (a dropped surface gets no frames). Continue when `STATE.md` says `STEP: 7 — Design`, or `STEP: 7 — Figma` in a project started earlier, or when the founder asks to run step 7 again in a project that is past it.

## 2. Questions (one area at a time, in the question dialog of the shared rules: `Area n/9`, the recommended default first)

Areas, in order, details in `${CLAUDE_SKILL_DIR}/references/areas.md`: design tool · brand and style direction (`ui-ux-pro-max` is an optional style reference: use `ui-ux-pro-max` only if installed, never copied; `impeccable` is optional critique, use it only if installed) · tokens and themes · type and spacing · component set · surfaces and navigation · flows · accessibility targets · the code naming rule. A new service or plugin: ask-before-adding.

**One list after a skipped design.** With `Design tool: skipped`, areas 2 to 9 are not asked one by one: `skip.md` shows them as one list.

**One fill-in turn.** Before building, compare the decisions for gaps and contradictions; the `designer` resolves each gap with the recommended default and lists it. Show all fill-ins as ONE numbered list for one approval turn ("default" approves all); a fill-in that changes an existing decision is asked on its own.

## 3. Build, in this order

How to do each one in the chosen tool is in its reference file.

1. **Tokens.** Colour, type and spacing in light and dark; no hard-coded value where a token exists. Export them to `docs/design/tokens.json` (same names, both modes).
2. **Components.** Design name = code name: a component is named exactly as the component the code will have (`PascalCase`, glossary words), with variants for every state it has. Record the rule in `DESIGN.md`. Every status word in `GLOSSARY.md` gets exactly one visual class (success, processing, warning, danger or neutral), listed in a status table in `DESIGN.md`; a status looks the same on every screen.
3. **Screens.** One frame set per surface (decision 0005); every screen in every state: empty, loading, error, partial, success, no permission, and offline on mobile; mobile and desktop layouts. Screens show real fields from `DOMAIN.md` and `openapi.yaml`; labels use `GLOSSARY.md` words. Every error, empty, partial, no-permission and blocked state says what happened, what the user can do, and what happens next. A screen that needs a field, status or API behaviour that is not in `DOMAIN.md` or `openapi.yaml` is not drawn as if it existed: the designer marks it `NEEDS BUILD PLUMBING` with the exact field and condition, and it goes into the open questions of `DESIGN.md`. Plus the required screens in `${CLAUDE_SKILL_DIR}/references/screens.md`: suspended tenant, export, delete, impersonation banner and legal pages (from `TENANCY-LIFECYCLE.md`), and the "please update" screen (blocking, below the API's minimum app version; from the release rules). A screen the records do not need is not drawn.
4. **Flows.** The main journeys, including sign-up to first value and the tenant lifecycle.
5. **Accessibility annotations** on every screen: contrast pairs, focus order, touch targets (at least 44 × 44 px on touch layouts; the visible control may be smaller when invisible padding makes up the rest; never below the WCAG 2.2 AA minimum of 24 × 24), text scaling, screen-reader labels.

## 4. Write `DESIGN.md`

`docs/design/DESIGN.md`: the design tool; a link for each component, screen and flow in the tool, if one is used; the naming rule; the token files; theme and accessibility targets; the table of design names and code names; the status table; every `NEEDS BUILD PLUMBING` item; open design questions marked as questions. Check: every screen in the records is there; every component has a code name; `tokens.json` has the names of the design's tokens; every word is in `GLOSSARY.md` (the `designer` reports a missing word; you add it).

## 5. The gate

1. Run the checks of section 4, plus: every surface with a user interface has its screens, every screen has all states, every required screen that applies exists.
2. Dispatch the `design-verifier` agent (subagent type `pavedline:design-verifier`), **blind**, once. Give it the file paths (`GLOSSARY.md`, `DOMAIN.md`, `openapi.yaml`, `decisions/`, `DESIGN.md`, `tokens.json`), the design tool, and what to read in it. Never give it your summary or the designer's.
3. It ends `DESIGN VERDICT: APPROVE` or `DESIGN VERDICT: REJECT — <reason>`. Write the verdict and every finding to `docs/reviews/07-design-review.md`; on REJECT the file lists the findings, so a fresh session resumes from it. A `REJECT` means rework and a narrow re-check, never arguing past it. Record each finding as fixed or accepted with a reason.
4. Only after `DESIGN VERDICT: APPROVE`, and when screens were drawn, show the founder the screens and ask for approval: then the founder approves the visual. The design-verifier never approves a visual (taste, layout and brand feel are the founder's call), and the founder's approval never replaces the verdict.

## 6. Close step 7

After `DESIGN VERDICT: APPROVE` and the founder's approval (skipped design: the verdict alone), edit `STATE.md` (see the `state` skill), time from `date "+%Y-%m-%d %H:%M"`:

```
STEP: 8 — Plan
LAST: <timestamp> — step 7 done: DESIGN.md, tokens.json, design tool <penpot, figma or skipped>; design-verifier APPROVE, see docs/reviews/07-design-review.md
NEXT: step 8 — plan the first wave (plan-graph)
```

When the project was already past step 7 (a design made or changed later), keep `STEP` and `NEXT` as they are: write only `LAST`, and list what the new design makes stale. A project that keeps its older `docs/reviews/07-figma-review.md` names that file in `LAST`.

Commit and close as in the shared rules: the closing block ends with `Next command:`, and this session stops. Step 8 plans the first wave from these records.
