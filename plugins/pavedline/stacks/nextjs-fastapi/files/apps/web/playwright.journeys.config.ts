import { setDefaultResultOrder } from 'node:dns'
import { defineConfig } from '@playwright/test'

// The journeys: what a user does, against the LOCAL deployment, as the test users. scripts/journeys.sh runs them after
// every local deploy, in two steps: the first one signs in and saves a session per user, this one uses the sessions.
// A trace records everything the browser sends, so this step never gets the passwords.
const {
  E2E_BASE_URL: baseURL,
  E2E_SESSION_DIR: sessions,
  E2E_USERS_FILE: users,
  E2E_REPORT: report,
} = process.env
if (!baseURL || !sessions)
  throw new Error('E2E_BASE_URL and E2E_SESSION_DIR are required: run scripts/journeys.sh')
if (users) throw new Error('E2E_USERS_FILE must not be set here: the journeys keep traces')

// *.localtest.me is this computer. IPv4 only, where the local cluster listens, and never through a proxy
// (on Linux, --no-proxy-server would still follow http_proxy).
const LOCAL_ONLY = [
  '--host-resolver-rules=MAP *.localtest.me 127.0.0.1',
  '--proxy-server=direct://',
]

// The same for requests that Playwright makes itself (page.request): they do not use the browser's rules.
setDefaultResultOrder('ipv4first')

export default defineConfig({
  testDir: './e2e/journeys',
  testMatch: '*.spec.ts',
  outputDir: './test-results/journeys',
  forbidOnly: true,
  retries: 0, // a journey that passes only sometimes is a failure
  workers: 2,
  globalTimeout: 600_000,
  reporter: [
    [process.env.CI ? 'github' : 'list'],
    ...(report ? [['json', { outputFile: report }] as const] : []),
  ],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: { args: LOCAL_ONLY },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
})
