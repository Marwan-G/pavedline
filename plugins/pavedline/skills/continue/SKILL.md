---
name: continue
description: Continues a Pavedline project in a fresh session. Reads STATE.md, does exactly one piece of work (the current step, or the next slice while building), records it, commits, prints the closing block with the next command, and stops. Use it at the start of a session, after /clear, or when the user says "continue", "go on" or "what is next" in a project that has a STATE.md.
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/**) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py *) Bash(git status*) Bash(git fetch*)
argument-hint: "[what to do instead of STATE.md's NEXT]"
---

# continue

One piece of work, start to end, in this session. The rules are in `${CLAUDE_PLUGIN_ROOT}/skills/state/references/finish-rules.md`: read them first.

## 1. Where we are

1. No `STATE.md`: say so, name `/pavedline:start`, and stop.
2. Read `CLAUDE.md`, `PRODUCT.md`, `STATE.md`, `WAITING.md` and `decisions/INDEX.md`. Open other records only when the piece of work needs them (the `state` skill, "What to read").
3. `git status` and `git fetch`. Uncommitted work, or a branch or hand-off for the slice in `NEXT`, means the last session stopped in the middle: finish that first.
4. Print three lines: where we are, what this session will do, how it ends (its exit check).

If the user gave an argument, it replaces `NEXT` for this session. If it skips a gate or a step, say what is skipped and ask.

## 2. Do it

Run the skill of the step in `STATE.md ▶ STEP`:

| STEP | Skill |
|---|---|
| 0 | `/pavedline:start` (the user types it) |
| 1 | `competitor-teardown`, `market-size`, `pricing-model`, `seo-foundation` |
| 2 | `mattpocock-skills:grilling` |
| 3 | `spec` |
| 4 | `system-design` |
| 5 | `domain-model`, then `db-schema`, then `multi-tenancy` (not for a single-tenant product), then `api-contract` |
| 6 | `system-architecture` |
| 7 | `design-system-contract` |
| 8 | `plan-graph` |
| 9 | `quality-gates`, for one slice |
| 10 | `deploy` |
| 11 | `lessons` |
| 12 | `go-to-production` |
| Grow | `content-ops` |

A step with several skills may take several sessions: when one skill is done and the step is not, `NEXT` names the next skill of the row, and `STEP` stays.

`NEXT` is the go to start this one piece. Everything a step asks on its own (a gate, a wave, a new service, production) is still asked.

When `NEXT` waits for the founder: show what is needed, with the exact steps, and ask whether it is done. If it is not, do another piece that is not blocked; if there is none, end as BLOCKED.

## 3. End

End in one of the three ways of the finish rules. Update `STATE.md` (`NEXT` names one concrete piece of work), run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py index` when a decision was added, commit, print the closing block with `Next command:` last, and stop.
