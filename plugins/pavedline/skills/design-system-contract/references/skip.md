# Step 7 without a design tool

Read this only when the decision says `Design tool: skipped`. No screen is drawn. What later steps read is still written, so nothing after step 7 waits for a design, and the look is judged on the running app.

**Ask once.** Show areas 2 to 9 as ONE numbered list: each with its recommended default and what it changes. Take an area already decided from its decision. Ask once: "Approve all (Recommended)" or "Change some". Write one decision for the whole list, beside the one for the design tool; it names all eight areas with their answers. This replaces the shared rules' one record per area and their area-by-area check. Compare the decisions for gaps before you show the list and put the fill-ins in it, so there is one approval; only one that changes an accepted decision is asked on its own.

Send the `designer` agent (subagent type `pavedline:designer`) to write, with the full path of this folder in its prompt:

1. **`docs/design/DESIGN.md`.** First line: `Design: skipped (decision NNNN)`, the number of the design-tool decision. Then: the naming rule; the components, each with its code name and states; every screen of every surface with every state (as in section 3 of the skill, required screens included), in words: the mobile and desktop layout, what it shows, the fields, the actions, the message of each state; navigation per surface; the main flows, as numbered steps; the status table; accessibility targets, and per screen the contrast pairs, touch targets, focus order and screen-reader labels; every `NEEDS BUILD PLUMBING` item; open questions. There are no node links.
2. **`docs/design/tokens.json`.** Start from `tokens-default.json`, beside this file (light and dark, every text colour at least 4.5:1 on both grounds). Change only what a decision asks for, and keep the same names in both modes and the contrast.

**The gate** is the skill's section 5: the `pavedline:design-verifier` checks words, data, states and accessibility in the two files against the records. There is no picture, so there is no visual approval now: step 10 asks the founder how it looks after the first deploy with a screen.

**A design later.** The founder can say "run step 7 again, with a design" between two pieces of work: the new design-tool decision supersedes this one and lists what it makes stale (`DESIGN.md`, `tokens.json`, the screens already built).
