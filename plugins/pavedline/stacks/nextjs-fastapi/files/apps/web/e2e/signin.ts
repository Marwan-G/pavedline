import { readFileSync } from 'node:fs'
import { expect, type Page } from '@playwright/test'

export type TestUser = { username: string; password: string; company: string }

/** The users scripts/local_signin.py made: one for each test company. */
export function testUsers(): [TestUser, TestUser, ...TestUser[]] {
  const users = JSON.parse(readFileSync(process.env.E2E_USERS_FILE ?? '', 'utf8')) as TestUser[]
  const [first, second, ...rest] = users
  if (!first || !second) throw new Error('the users file needs a user of each test company')
  return [first, second, ...rest]
}

/** Fill in Logto's own sign-in page, from the app's link. */
export async function submitSignIn(page: Page, username: string, password: string) {
  await page.goto('/')
  await page.getByRole('link', { name: 'Sign in' }).click()
  await page.locator('input[name=identifier]').fill(username)
  const field = page.locator('input[name=password]')
  if (!(await field.isVisible())) await page.locator('button[type=submit]').click()
  // Playwright's own error would print the password.
  await field.fill(password).catch(() => {
    throw new Error('the password field could not be filled')
  })
  await page.locator('button[type=submit]').click()
}

export async function signIn(page: Page, user: TestUser) {
  await submitSignIn(page, user.username, user.password)
  await expect(page.getByTestId('user-name')).toHaveText(user.username)
}
