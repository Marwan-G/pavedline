# Step 7 in Figma

Read this only when the decision says `Design tool: figma`.

## Before anything else

- The Figma plugin is optional in Pavedline. If its tools are missing: `/plugin install figma@claude-plugins-official`, then restart Claude Code. Add it to `WAITING.md` (kind `approval`; unblocks: step 7), and stop.
- **No Full seat after all** (a free plan, or a View or Collab seat; `whoami` shows it): say so and offer to skip the design instead, or to wait until the seat is there. Record the answer. Never stop without this choice.
- If the Figma login is missing, stop and add it to `WAITING.md` (what: connect the Figma plugin and log in; where: `/mcp`, then the Figma sign-in; unblocks: step 7). Do not design offline.
- Check the plan and seat with the Figma `whoami` tool. Code Connect is documented for a Full or Dev seat on a Professional or higher plan, but the MCP mapping tool refused a Professional plan in a real run (it said mappings need an Organization or Enterprise plan; `sources.md`). So: try the mapping once; if it is refused, use the name table and say why. Do not promise Code Connect to the founder in advance.
- Figma limits read calls for the MCP (`sources.md`): on a Full or Dev seat, 200 a day and 10 a minute on Professional. Writes are exempt. The designer and the blind check both read, so read a page or frame set per call (`get_metadata` on the page), never one node at a time. If the per-minute limit is hit, wait a minute and go on. If the daily limit is hit, stop, add it to `WAITING.md` (what: the Figma daily read limit; unblocks: step 7 resumes the next day) and resume from the records.
- A Figma file is a new resource: follow the ask-before-adding rule (what it is, what it will do, why nothing in use does it, its verified cost) and create ONE new private file only after the founder says so. Never put its link, file key or node ids in anything outside `docs/design/DESIGN.md` (node ids may also appear in `docs/reviews/07-design-review.md`).

## Build with

Load each of the Figma plugin's skills before its tool: `figma-use` (before every `use_figma` write), `figma-generate-library` (variables, components), `figma-generate-design` (screens from the records), `figma-use-figjam` (flows), `figma-code-connect` (the mapping). Open a session for the file first; search the existing library before drawing.

- **Tokens** are Figma variables; **Figma name = code name** for every component; **screens** are frames, one frame set per surface.
- **FigJam flow.** A FigJam board (`figma-use-figjam`) in the same team as the design file, never left in drafts.
- **Code Connect.** Try to map each component to its code name with `figma-code-connect` (React for this stack). If the account or tool refuses (plan or seat), write the Figma-name to code-name table in `DESIGN.md` and say plainly that Code Connect was not available and the refusal text.

## In `DESIGN.md`, also

The Figma file name; node links for tokens, each component, each surface's frames, the FigJam flow and every required screen; the Code Connect status or the name table. `tokens.json` names match the Figma variables.

## For the gate

Give the `design-verifier` the Figma page and frame-set ids too; it reads a page per call. In the review file a finding may cite node ids; that file is the only other place they may appear.
