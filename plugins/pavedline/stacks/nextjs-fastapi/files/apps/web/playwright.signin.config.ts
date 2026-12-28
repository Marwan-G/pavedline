import { defineConfig } from '@playwright/test'

// Real sign-in, in a real browser, against the LOCAL deployment. Run after scripts/deploy_local.sh, with the test users of
// the Secret logto/test-users in a file that only you can read:
//   E2E_BASE_URL=http://app.localtest.me:8080 E2E_USERS_FILE=<file> pnpm --filter @app/web exec playwright test -c playwright.signin.config.ts
const { E2E_BASE_URL: baseURL, E2E_USERS_FILE: users } = process.env
if (!baseURL || !users) throw new Error('E2E_BASE_URL and E2E_USERS_FILE are required')

export default defineConfig({
  testDir: './e2e',
  testMatch: '*.cluster.spec.ts',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? 'github' : 'list',
  // No trace, video or screenshot: they would hold the typed password.
  use: { baseURL, trace: 'off', video: 'off', screenshot: 'off' },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
})
