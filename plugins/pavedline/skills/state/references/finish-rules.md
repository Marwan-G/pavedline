# Finish rules: every piece of work has an end

One home for how a session, a slice, a wave and a step end. Every step skill follows it.

## One piece of work per session

| Where you are | The piece of work | It ends when |
|---|---|---|
| Steps 0 to 8, 10, 11, 12 | one step (a step with several skills may take one session per skill; `NEXT` then names the next skill) | its outputs are written and its gate is answered |
| Step 9, building | one slice | the slice is merged, or parked |
| Grow | one run | its report is written |

When it ends: update `STATE.md`, commit, print the closing block and **stop**. Do not start the next piece in the same window, even when the answer would be "go". Everything the next session needs is in the repository, so a fresh window is cheaper and sharper than a long one. If the conversation was compacted and the piece is still open, finish only what is in hand, record the rest as `NEXT` and stop.

The founder starts the next piece by typing the next command. That is the go for starting it. It is never an approval of a gate, a wave, a merge outside an approved wave, a release or a paid service: those are asked on their own, inside the piece they belong to.

## Three ways to end

A step or slice always ends in one of these. "Still open" is not one of them.

1. **DONE:** every exit check passed.
2. **DONE, WITH CARRIED ITEMS:** the outputs are usable and what is left does not make them wrong. Each open item gets an entry in `docs/CARRIED.md` (id, what is open, what closes it, by when) and one short line under `STATE.md ▶ LEFT BEHIND`. Never carry a failing test on money, sign-in, tenancy or lost data, a blocker from a reviewer, or a gate that did not run.
3. **BLOCKED:** it cannot go on without the founder or an outside event. Write the one thing needed in `WAITING.md`, set `NEXT` to other work that is not blocked if there is any, and stop.

`WAITING.md` takes only what a person must give, in six kinds: `account`, `money`, `key`, `approval`, `production`, `taste`. A sign-in, a click or a look at a screen of the local product to check that it works never goes to `WAITING.md`: it is your work (run the journeys, or open the app in the browser). Whether the founder likes the look is `taste`. What cannot be checked here (a phone, an outside service) is a carried item that says what is not covered. Ask for a waiting item once, with exact steps. If the rest of the step is proven, close the step as DONE, WITH CARRIED ITEMS; an item whose `Must close before` is step 12 is closed by a slice of the last wave or the integration wave, and step 12 starts only when none of those is open. An item marked `no deadline` stops nothing.

## Limits

- **A wave has at most 6 slices.** `plan_graph.py check` refuses a bigger one unless its building has started. More work is the next wave.
- **A slice gets at most two fix rounds** after its first review. If a blocker is still there, stop: split the slice or park it, and ask the founder which. **Parked** means it leaves this wave: its branch stays, its section moves out of the plan, its tests go to the plan header's `Deferred:` line, and one carried item says why. The wave then goes on without it.
- **A design comparison gets at most two fix rounds.** What is left goes to the founder as one list: accept, or carry.
- **At most 10 carried items.** With 10 open, the next wave starts with a slice that closes some.
- **A step asks only its own areas.** An idea that appears on the way becomes one file in `docs/intent/`, `Status: proposed`. It does not add an area, a round or a slice to the work in hand.
- **A finished step stays finished.** It reopens only for a changed decision (the re-entry rule), never to polish.
- **Decide once.** A choice that is easy to undo takes the recommended default, one line in the current decision. A decision file is for a choice that is hard to undo, costs money, or changes an earlier decision.

## The closing block

The last thing in every session that changed anything:

```
Result:         DONE | DONE, WITH CARRIED ITEMS (C1, C2) | BLOCKED (F3)
Done:           what landed
Changed:        the files
Agents:         builder (slice 1.2) · reviewer: APPROVE · adversary: APPROVE   (or: none, the main session did it)
Waiting on you: every open item in WAITING.md, or none
Next:           the exact next piece of work, the same as STATE.md ▶ NEXT
Clear-safe:     yes, or no and why
Next command:   /pavedline-next   (clears this window and starts it)
                without that command: /clear, then /pavedline:continue
```

`Next command:` is always the last thing printed, also when the result is BLOCKED (then it names the command to run once the founder has done their part). `Clear-safe` is yes only when nothing is running and the records are committed.

## Agent names

Before dispatching an agent, print one line: `Agent: <name> — <what it does now>`. Put the name in the dispatch description too (`reviewer: slice 1.2`). When it returns, print `Agent: <name> — <its verdict or result>`. Work the main session does itself is called `main session`, never an agent. The same names go on the `Agents:` line.
