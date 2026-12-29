import { setDefaultResultOrder } from 'node:dns'
import { defineConfig } from '@playwright/test'

// Real sign-in, in a real browser, against the LOCAL deployment. Run after scripts/deploy_local.sh, with the test users of
// the Secret logto/test-users in a file that only you can read:
//   E2E_BASE_URL=http://app.localtest.me:8080 E2E_USERS_FILE=<file> pnpm --filter @app/web exec playwright test -c playwright.signin.config.ts
const { E2E_BASE_URL: baseURL, E2E_USERS_FILE: users } = process.env
if (!baseURL || !users) throw new Error('E2E_BASE_URL and E2E_USERS_FILE are required')

// *.localtest.me is this computer. IPv4, where the local cluster listens, and never through a proxy
// (on Linux, --no-proxy-server would still follow http_proxy).
const LOCAL_ONLY = [
  '--host-resolver-rules=MAP *.localtest.me 127.0.0.1',
  '--proxy-server=direct://',
]

// Requests that Playwright makes itself (page.request) do not use the browser's rules: IPv4 first for them.
setDefaultResultOrder('ipv4first')
// With one of these Playwright would use a browser on another computer.
for (const name of ['PW_TEST_CONNECT_WS_ENDPOINT', 'SELENIUM_REMOTE_URL']) delete process.env[name]

export default defineConfig({
  testDir: './e2e',
  testMatch: '*.cluster.spec.ts',
  outputDir: './test-results/signin', // emptied at every start: not the folder of the journeys
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  globalTimeout: 300_000,
  reporter: process.env.CI ? 'github' : 'list',
  // Nothing of a failed run is kept: a trace, a screenshot and even the page description hold the typed password.
  preserveOutput: 'never',
  use: {
    baseURL,
    trace: 'off',
    video: 'off',
    screenshot: 'off',
    launchOptions: { args: LOCAL_ONLY },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
})
