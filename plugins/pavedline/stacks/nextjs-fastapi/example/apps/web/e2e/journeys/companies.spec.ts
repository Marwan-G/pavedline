import { expect, test } from './journey'

const users = [
  { name: 'test_a_member', company: 'Test company A', other: 'test_b_member' },
  { name: 'test_b_member', company: 'Test company B', other: 'test_a_member' },
]

for (const { name, company, other } of users) {
  test(`an item of ${company} stays inside ${company}`, async ({ openAs, look, allowErrors }) => {
    const mine = await openAs(name)
    await mine.goto('/items')
    await mine
      .getByRole('link', { name: `Item of ${company}` })
      .first()
      .click()
    await expect(mine.getByRole('heading', { name: `Item of ${company}` })).toBeVisible()
    await look(mine, 'own-item')

    allowErrors(/404 .*\/items\/[0-9a-f-]+\)$/) // the browser reports this page, which is not found
    const theirs = await openAs(other)
    const answer = await theirs.goto(mine.url())
    expect(answer?.status()).toBe(404)
    expect(await theirs.content()).not.toContain(company)

    await theirs.goto('/items')
    await expect(theirs.getByRole('listitem').first()).toBeVisible()
    await expect(theirs.getByRole('main')).not.toContainText(company)
  })
}
