# Question areas for step 7

One area at a time: options, a recommended default, what it changes. "Default" is valid.

1. **Design tool.** Ask: "Where do you want to see your screens before they are built?" Options: Penpot on this computer (default: free, open source, no account; the first time about 3.4 GB of disk, and about 2.5 GB of memory while designing; it fetches fonts from Google, which can be switched off) · Figma (only with a paid account with a Full seat; ask if they have one: a "paid Figma account with a Full seat"; one private design file and one FigJam file) · skip the design (nothing to install; the screens are described in words and you judge the look on the running app). Changes: whether screens are drawn before they are built. It can be changed later.
2. **Brand and style direction.** Tone, one primary colour, one accent, light and dark. Default: a restrained neutral palette with one accent. `ui-ux-pro-max` (only if installed) may suggest styles; the founder picks.
3. **Tokens and themes.** Groups: colour (light, dark), type, spacing, radius. Default: semantic names (`surface`, `text`, `accent`), never raw colours.
4. **Type and spacing.** One text family, a modular scale, a 4-point spacing grid. Default: system font stack for speed and Core Web Vitals.
5. **Component set.** The smallest set the screens need. Default: button, input, select, checkbox, table, card, dialog, toast, banner, nav, empty state.
6. **Surfaces and navigation.** One frame set (or list of screens) per surface from decision 0005; navigation per surface.
7. **Flows.** Which journeys to draw or describe. Default: sign-up to first value, the tenant lifecycle, one error path.
8. **Accessibility targets.** From the step-4 decision (default WCAG 2.2 AA); touch targets (default 44 × 44 px on touch layouts, never below 24 × 24), text scaling, focus order.
9. **Code naming rule.** Default: design name = code name, `PascalCase` components, token names equal CSS variable names.
