---
name: upgrade
description: Brings a project started with an older Pavedline up to the installed version without restarting it, and without touching its code, decisions, providers or current step. Reports first, then adds the new record files, shortens an oversized STATE.md with a full copy kept, updates the working rules in CLAUDE.md after a yes, and stamps the version. Use it when the session start says the project is older, or when the user asks to upgrade or to use new Pavedline features in an existing app.
disable-model-invocation: true
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/**) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/upgrade_project.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/upgrade_project.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py *) Bash(git status*) Bash(git diff*) Bash(git log*)
---

# upgrade

The project keeps its step, its wave, its code and every decision, including its providers (a project on Clerk stays on Clerk). Only the way of working changes. It is one commit; `git revert` undoes it.

## 1. When

Run it between slices, in the main working tree, on the branch the records live on. Another session building a slice in its own worktree may go on: it writes only its hand-off. If `STATE.md ▶ OWNER` is another session, stop and say so.

## 2. Report

```
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/upgrade_project.py
```

Show in plain words: the two versions, where the project continues, what will be added, what is too long and what it costs each session (characters divided by 4 is about the tokens). `optional:` lines are starter files this project does not have: mention them in one sentence and add none unless asked. Then ask once: "Upgrade the records now?" (yes (Recommended) / not now).

## 3. Apply

The tree must be clean; commit the user's work only with their yes. Then:

```
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/upgrade_project.py --apply
```

It adds files and changes none. Do not commit yet.

## 4. Shorten STATE.md, losing nothing

Only when the report says `to shorten: STATE.md`.

1. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py archive-state` keeps a full copy in `docs/archive/`.
2. Every open item in `LEFT BEHIND` gets an entry in `docs/CARRIED.md` with an id. Copy the facts; do not judge them. One that looks closed is kept and marked `(looks done, confirm?)`.
3. Rewrite `STATE.md`: one short line per field, `LEFT BEHIND` as `- C1 · short title`. `LAST` is the last event only.
4. Check that nothing was dropped: every id, decision number and file name in the archived copy is in the new `STATE.md`, in `docs/CARRIED.md`, or is history that the archive holds. List the last kind for the user.
5. More than 10 carried items is expected the first time. Show them as one list and ask which to drop. Do not drop any yourself; the next wave closes the rest.
6. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py check` says what is still over.

`GLOSSARY.md`, `SYSTEM-GUARDRAILS.md` and the decisions stay as they are, whatever their size: they are searched now, not read whole.

## 5. WAITING.md

When the report says `waiting without a kind`, show those lines of `WAITING.md`, each with the kind you propose (`account`, `money`, `key`, `approval`, `production` or `taste`), and add the kinds after one yes. A line that fits none (a sign-in, a click, a look at a local screen) is not the user's work: after the same yes it moves to `docs/CARRIED.md` with an id. Never drop one.

The text above the items may still carry the old rule ("logins, dashboard clicks"). Show the text of `${CLAUDE_PLUGIN_ROOT}/templates/WAITING.md` beside it and, with the same yes, replace only what stands above the first item. Every item stays.

## 6. The project's CLAUDE.md

It carries the old working rules and wins over this plugin. Compare it with `${CLAUDE_PLUGIN_ROOT}/templates/CLAUDE.md` in three sections only: **Reading order**, **Wave protocol**, **Opening and closing blocks**. Show the exact change as a diff, keep every line the user added, and edit after a yes. If they say no, note in the commit that the project keeps its own rules.

## 7. Offer self-testing

Only when the report says `can add: self-testing`, and no file in `docs/intent/` asks for it already. Ask once: "Add self-testing to a coming wave? After every local deploy, Pavedline then signs in and tests your product in a real browser." (yes (Recommended) / not now). On a yes, write `docs/intent/<date>-self-testing.md` from the template with `Status: accepted` and `Source: founder`; its proposed outcome names the guide: `skills/upgrade/references/self-testing.md` of the installed Pavedline plugin (never a path of this computer). The next time a wave is planned (step 8), it becomes one slice of it. This upgrade changes no code.

## 8. Finish

Commit everything as one commit (`Upgrade to Pavedline <version>`), print the closing block, and end with `Next command:`. Do not start the next piece of work here.
