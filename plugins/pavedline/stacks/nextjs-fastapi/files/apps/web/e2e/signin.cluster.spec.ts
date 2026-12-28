import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { signIn, submitSignIn, testUsers } from './signin'

const MAX_COOKIE_BYTES = 4096 // a browser silently drops a larger one

for (const user of testUsers()) {
  test(`${user.username} signs in and out`, async ({ page, context, baseURL }) => {
    await signIn(page, user)
    expect(new URL(page.url()).origin).toBe(new URL(baseURL ?? '').origin)

    const session = (await context.cookies(baseURL)).filter((c) => c.name.startsWith('logto_'))
    expect(session).toHaveLength(1)
    for (const c of session) {
      expect(c.httpOnly).toBe(true)
      expect(c.name.length + c.value.length).toBeLessThan(MAX_COOKIE_BYTES)
    }
    const { violations } = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
      .analyze()
    expect(violations).toEqual([])

    await page.getByRole('link', { name: 'Sign out' }).click()
    await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
    await page.goto('/')
    await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
  })
}

test('a wrong password does not sign in', async ({ page }) => {
  const answer = page.waitForResponse((r) => r.url().includes('/verification/password'))
  await submitSignIn(page, testUsers()[0].username, 'not-the-password')
  const status = (await answer).status()
  expect(status).toBeGreaterThanOrEqual(400)
  expect(status).toBeLessThan(500)
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})

test('an invented answer from Logto does not sign in', async ({ page }) => {
  await page.goto('/auth/callback?code=invented&state=invented')
  await expect(page.getByRole('heading', { name: 'Sign-in did not work' })).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})

test('a broken session cookie means signed out, not an error', async ({ page, context }) => {
  await signIn(page, testUsers()[0])
  const cookies = await context.cookies()
  const session = cookies.filter((c) => c.name.startsWith('logto_'))
  await context.addCookies(session.map((c) => ({ ...c, value: `x${c.value.slice(1, -5)}` })))
  const res = await page.goto('/')
  expect(res?.status()).toBe(200)
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})
