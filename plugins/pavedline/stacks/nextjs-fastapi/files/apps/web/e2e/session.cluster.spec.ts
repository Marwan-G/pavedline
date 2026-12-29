import { join } from 'node:path'
import { test } from '@playwright/test'
import { signIn, testUsers } from './signin'

// Saves one signed-in browser session per test user, for the journeys: they never see a password. scripts/journeys.sh
// sets the folder, which only you can read, and removes it. Nobody signs out here: that would end the saved session.
const dir = process.env.E2E_SESSION_DIR

for (const user of testUsers()) {
  test(`a session is saved for ${user.username}`, async ({ page, context }) => {
    test.skip(!dir, 'E2E_SESSION_DIR is not set')
    await signIn(page, user)
    await context.storageState({ path: join(dir ?? '', `${user.username}.json`) })
  })
}
