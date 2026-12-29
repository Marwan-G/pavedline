import { expect, test } from './journey'

test('a user finds an item of the company and opens it', async ({ openAs, look }) => {
  const page = await openAs('test_a_member')
  await page.goto('/items')
  await look(page, 'list')
  await page.getByRole('link', { name: 'Item of Test company A' }).first().click()
  await expect(page.getByRole('heading', { name: 'Item of Test company A' })).toBeVisible()
  await expect(page.getByRole('main')).toContainText('100 EUR')
  await look(page, 'item')
})

test('without a user the items page asks to sign in', async ({ page, look }) => {
  await page.goto('/items')
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByRole('listitem')).toHaveCount(0)
  await look(page, 'signed-out')
})
