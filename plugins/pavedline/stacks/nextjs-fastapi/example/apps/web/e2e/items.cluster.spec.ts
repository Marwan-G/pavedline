import { expect, test } from '@playwright/test'
import { signIn, testUsers } from './signin'

const users = testUsers()

for (const user of users) {
  test(`${user.username} sees only the items of ${user.company}`, async ({ page }) => {
    await signIn(page, user)
    await page.goto('/items')
    await expect(page.getByRole('listitem')).toHaveText([new RegExp(`^Item of ${user.company}:`)])
    for (const other of users.filter((u) => u.company !== user.company))
      await expect(page.getByRole('main')).not.toContainText(other.company)
  })
}

test('without a user the items page asks to sign in', async ({ page }) => {
  await page.goto('/items')
  await expect(page.getByRole('listitem')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})
