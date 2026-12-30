---
name: start
description: Starts a new Pavedline product (step 0). Checks the machine, shows the blueprint (a local page with the diagram of what will be built, where the user keeps or changes each choice), copies the project templates and records each answer as a decision. Run it once, in the repository of the new product, by typing /pavedline:start.
disable-model-invocation: true
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/blueprint/blueprint.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/blueprint/blueprint.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/start_project.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/start_project.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py *) Bash(date *) Bash(git rev-parse *) Bash(git init*) Bash(git add *) Bash(git commit *)
---

# start

Step 0 of Pavedline. You run it in the repository of the new product. Follow the steps in order. Do not skip ahead. In the chat, do not batch questions.

## 1. Check the machine

Run:

```
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py
```

Then run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/blueprint/blueprint.py --check`. When it says a page can be opened here, install nothing yet: do sections 2 and 3 first, so the user sees what each tool is for before being asked to install it, and come back to the installs below before section 4. When it says no page, do the installs now.

If the last line says a required check failed, follow the `doctor` skill's install rule: tell the user what it will install, why (which Pavedline step needs it) and the exact command, then run it; Claude Code's permission prompt is the user's approval point. Never use `sudo`. Re-run the checker afterwards. Stop here only if the user refuses an install (add it to `WAITING.md`) or a command fails; then tell the user to fix it and run `/pavedline:start` again.

## 2. Say the privacy line

Print this line verbatim, before the first question:

Pavedline collects nothing. Every answer stays in your own repository.

## 3. Show the blueprint

When `--check` said a page can be opened, use the page. It shows the two diagrams (this machine, the cloud) and carries all seven questions with their recommended answers, so the user approves one picture instead of answering one question after another. Follow the `blueprint` skill: it opens the page, waits, and gives you the answers in `docs/business/BLUEPRINT.json`. Then run the installs of section 1 that are still open, and go to section 4: the questions below are answered.

Use the chat questions below only when there is no page, the user prefers the chat (exit code 4), or nobody answered (exit code 5).

### The same questions in the chat, one at a time

Before question 1: if `docs/business/VISION.md` exists, read it; it is the founder's full vision. Propose answer 1 as one paragraph drawn from it. For each later question, what the vision says is offered as the default, never taken as the answer: every question is still asked as its skill says (`architecture-intake`, `compliance`) and recorded. The file itself is not changed.

Ask one question at a time, in this order, through the question dialog (`AskUserQuestion`), so the user always sees where they are and what to do next:

- **Header.** `Q1 of 7` to `Q7 of 7`. A follow-up adds a part number: the isolation model is `Q2.1 of 7`, the compliance follow-ups are `Q3.1 of 7` to `Q3.3 of 7`. Follow-ups come before the next numbered question. A header is at most 12 characters.
- **Options.** A dialog has 2 to 4 options; Claude Code adds "Other" for the user's own words, and "default" typed there means the default. In a single-choice question the default is the first option, labelled "(Recommended)", and each option's description says what it changes.
- **Question 1.** With `docs/business/VISION.md`, the proposed paragraph is the question text, with the options "Accept as written (Recommended)" and "Change it". On "Change it", take the new paragraph and confirm it once. Without `docs/business/VISION.md`, ask it in plain text.
- **Surfaces** is a multi-select of the four surfaces. The question text says "Recommended: all four".
- **Open questions** (question 1 without a vision, the compliance countries and rule set) have no options and are asked in plain text.
- Once the user answers, note it and ask the next question in the same turn.

**Plain text** (an open question, or a headless run with no dialog). List the options, the default and what each changes, then end the message with one line: `Reply with an option, "default" or your own answer. Next: <the next question, by number and topic>.` After question 7 the next thing is "create the project files" (section 4). Never end a turn on a question without this line or the dialog.

1. **What are you building?** One paragraph: who it serves, the problem, the one thing it must do well. Options only when a vision gives a proposed paragraph (above).
2. **Multi-tenant?** Follow the `architecture-intake` skill for this question.
3. **Compliance.** Follow the `compliance` skill. It uses its own exact wording.
4. **Solo or team?** Default: solo. Team means parallel sessions in their own worktrees, and approvals move to GitHub pull requests.
5. **Surfaces.** Follow the `architecture-intake` skill (default: all four).
6. **Database: in Kubernetes (CNPG) or a managed service?** Follow the `architecture-intake` skill.
7. **Local runtime.** Follow the `architecture-intake` skill.

Say plainly, once, before or after the questions: the cloud provider is NOT asked now. It is chosen at step 12, when the product is ready for production. Production accounts (cloud, domain, app stores) are asked just in time, when a step needs them. The design tool is asked at step 7; Figma is a choice there, never needed.

Do not ask anything else at step 0. If the user volunteers more, note it in the matching decision and move on.

## 4. Create the project files

First check the target is a git repository:

```
git rev-parse --is-inside-work-tree
```

If it is not, ask the user before running `git init`. Never initialise silently. If the user says no, stop and explain that Pavedline keeps its records in git.

Propose the project name: a short kebab-case slug (letters, digits, hyphens) made from answer 1. Show it and let the user confirm or change it. It also names the local cluster `pavedline-<project>`. Take the mode from answer 4 (`solo` or `team`). Then run, from the repository root:

```
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/start_project.py --target . --name <name> --mode <solo|team>
```

The script never overwrites. If it exits 1 and lists `conflict:` lines, write nothing yourself. Show the conflicts and ask the user whether to move those files aside or to start elsewhere, then stop.

## 5. Record the answers

- From a blueprint: the product statement, each step-0 answer and the compliance follow-ups come from `docs/business/BLUEPRINT.json` (an empty follow-up is recorded as "unknown"). Its `pace` goes into decision `0004` as one line, `Pace: essentials` or `Pace: every`. Its step-4 answers are not decisions yet; step 4 checks them. Commit the file with the rest.
- Write answer 1 into `PRODUCT.md`, replacing the placeholder paragraph. One paragraph only.
- Write exactly one decision record per question, seven in all, in `decisions/`, in the format of `decisions/0000-template.md`, numbered in question order: `0001` product statement (question 1, also in `PRODUCT.md`), `0002` multi-tenancy (question 2; the isolation model, if asked, goes in the same record), `0003` compliance (question 3; one record for yes or no, written as the `compliance` skill says), `0004` solo or team, `0005` surfaces, `0006` database, `0007` local runtime. File name: `NNNN-short-title.md`. Status `accepted`, date from `date +%F`, "Stale outputs" `none`. Answer each record's "Guardrails" section as the `guardrails` skill says; the first record that introduces a guardrail (multi-tenancy or compliance, usually) creates `SYSTEM-GUARDRAILS.md`.
- In each Consequences section say what the answer means for later steps (see the `architecture-intake` skill).

## 6. Point STATE.md at step 1

Edit `STATE.md` (see the `state` skill for the rules) and set these lines. Take the timestamp from `date "+%Y-%m-%d %H:%M"`, never from memory.

```
STEP: 1 — Market + SEO research
LAST: <timestamp> — step 0 done: PRODUCT.md and decisions 0001–0007 written
NEXT: step 1 — ask which competitors and sites the founder already has in mind, then start the market and SEO research
```

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/records.py index` to make `decisions/INDEX.md`, then commit the new files in one commit. If the repository already has commits by someone else, ask the user for a go before committing.

## 7. Close

End with a short summary:

- what was created (files and the decisions, one line each);
- anything only the user can do (for example an install the user refused): add each to `WAITING.md` as `- Fn · kind · what · where/how · what it unblocks` and list it here;
- the next step: market and SEO research.

Then print the closing block of `${CLAUDE_PLUGIN_ROOT}/skills/state/references/finish-rules.md`, with `Next command:` last, and stop. Step 1 starts in a fresh session, when the user runs that command. Do not start it on your own.
