# Continue, clear, continue: how you save tokens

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

The commands: [README](../README.md#commands). What each step writes: [the steps](steps/00-start.md).
