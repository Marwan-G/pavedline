import { existsSync } from 'node:fs'
import { join } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { type BrowserContext, test as base, expect, type Page } from '@playwright/test'

type Seen = { errors: string[]; allowed: RegExp[]; looks: number }

type Journey = {
  /** A new browser for this test user, already signed in. Never sign out: other journeys use the same session. */
  openAs: (username: string) => Promise<Page>
  /** Look at the page as it is now: keep a screenshot, and fail on an accessibility problem. Call it for every state. */
  look: (page: Page, state: string) => Promise<void>
  /** Name the browser errors that this journey causes on purpose; any other error fails it. */
  allowErrors: (...errors: RegExp[]) => void
  seen: Seen
}

function watch(context: BrowserContext, seen: Seen) {
  context.on('weberror', (e) => seen.errors.push(e.error().message))
  context.on('console', (m) => {
    if (m.type() === 'error') seen.errors.push(`${m.text()} (${m.location().url})`)
  })
}

/**
 * The test of a journey. It also fails when a page reports an error, and when it never looked at a page: a journey that
 * checks nothing must not pass.
 */
export const test = base.extend<Journey>({
  seen: [
    async ({ browserName: _ }, use, testInfo) => {
      const seen: Seen = { errors: [], allowed: [], looks: 0 }
      await use(seen)
      const errors = seen.errors.filter(
        (e) => !seen.allowed.some((allowed) => e.search(allowed) >= 0),
      )
      expect(errors, 'errors in the browser').toEqual([])
      if (testInfo.status === 'passed')
        expect(seen.looks, 'this journey never called look()').toBeGreaterThan(0)
    },
    { auto: true },
  ],

  context: async ({ context, seen }, use) => {
    watch(context, seen)
    await use(context)
  },

  allowErrors: async ({ seen }, use) => {
    await use((...errors) => {
      seen.allowed.push(...errors)
    })
  },

  openAs: async ({ browser, seen }, use) => {
    const opened: BrowserContext[] = []
    await use(async (username) => {
      const session = join(process.env.E2E_SESSION_DIR ?? '', `${username}.json`)
      if (!existsSync(session))
        throw new Error(`no session for ${username}: run scripts/journeys.sh`)
      const context = await browser.newContext({ storageState: session })
      opened.push(context)
      watch(context, seen)
      return context.newPage()
    })
    for (const context of opened) await context.close()
  },

  look: async ({ seen }, use, testInfo) => {
    await use(async (page, state) => {
      seen.looks += 1
      await page.screenshot({ path: testInfo.outputPath(`${state}.png`), fullPage: true })
      const { violations } = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze()
      const problems = violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)
      expect(problems, `accessibility of "${state}"`).toEqual([])
    })
  },
})

export { expect }
