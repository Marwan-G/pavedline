// /pavedline-next: clear this window, then start the next piece of work in the fresh one.
// Claude and settings hooks cannot clear a session; a mod can run the built-in /clear. It runs only when the person
// types the command: nothing here clears a session on its own. Records live in the repository, so nothing is lost;
// the old conversation stays available through /resume.
// Mods: https://code.claude.com/docs/en/plugins/mods/overview (checked 2026-12-26, tried on Claude Code 2.1.358).
const NAME = 'pavedline-next'
const BY_HAND = 'Type /clear, then /pavedline:continue'

async function nextAction($) {
  try {
    const text = await $.fs.read(`${await $.session.root()}/STATE.md`)
    return { project: true, next: (/^NEXT:[ \t]*(.*)$/m.exec(text)?.[1] ?? '').trim().slice(0, 300) }
  } catch {
    return { project: false, next: '' }
  }
}

export const register = on => {
  on('session.start', async ($, e, next) => {
    try {
      await $.command.register({ name: NAME, description: 'Clear this window and start the next Pavedline piece of work' })
    } catch {
      // the name is taken: the two commands by hand still work
    }
    return next(e)
  })

  on('command.run', { command: NAME }, async $ => {
    const { project, next } = await nextAction($)
    if (!project) return { text: 'No Pavedline project here. /pavedline:start creates one.' }
    if (!next || /^none\b/i.test(next)) return { text: 'STATE.md names no next action. Run /pavedline:continue to set one.' }
    // After this command has returned, so /clear is not queued behind it.
    $.clock.after(200, async () => {
      try {
        await $.command.run({ command: 'clear', args: '' })
        await $.command.run({ command: 'pavedline:continue', args: '' })
      } catch {
        void $.ui.toast(`Pavedline could not start the next piece by itself. ${BY_HAND}`)
      }
    })
    return { text: `Starting fresh. Next: ${next}` }
  })
}
