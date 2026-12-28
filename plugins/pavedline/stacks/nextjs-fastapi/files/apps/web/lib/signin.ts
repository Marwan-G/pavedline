import 'server-only'
import { type LogtoNextConfig, UserScope } from '@logto/next'
import { getAccessTokenRSC, getLogtoContext } from '@logto/next/server-actions'
import { cache } from 'react'

/** Sign-in with Logto, on the server only. scripts/local_signin.py makes every value on your machine; for staging and
 * production the first auth slice adds them to the chart's values and the vault. */
export type Session =
  | { state: 'not-configured' | 'signed-out' | 'no-company' }
  | { state: 'signed-in'; userName: string; organizationId: string; apiToken: string }

export type SignInConfig = LogtoNextConfig & { cookieSecret: string; resources: [string] }

/** Null when a value is missing: the app then runs without sign-in and says so. */
export function signInConfig(
  env: Record<string, string | undefined> = process.env,
): SignInConfig | null {
  const {
    LOGTO_ENDPOINT: endpoint,
    LOGTO_APP_ID: appId,
    LOGTO_APP_SECRET: appSecret,
    LOGTO_COOKIE_SECRET: cookieSecret,
    APP_BASE_URL: baseUrl,
    API_AUDIENCE: audience,
  } = env
  if (!endpoint || !appId || !appSecret || !cookieSecret || !baseUrl || !audience) return null
  return {
    endpoint,
    appId,
    appSecret,
    cookieSecret,
    baseUrl,
    cookieSecure: baseUrl.startsWith('https:'),
    resources: [audience],
    scopes: [UserScope.Organizations],
  }
}

/** The user's first company. A product where one user has several companies adds its own choice here. */
export function firstOrganization(claims?: { organizations?: string[] }): string | undefined {
  return claims?.organizations?.[0]
}

/** Only the error's name: its message can hold parts of a token. */
export function logSignInError(step: string, error: unknown): void {
  console.error(`sign-in: ${step} failed: ${error instanceof Error ? error.name : 'unknown error'}`)
}

/** Who is signed in, for a page. A page cannot write cookies, so a renewed token is not saved;
 * `cache` keeps it for the whole page, so one page renews it once. */
export const getSession = cache(async (): Promise<Session> => {
  const config = signInConfig()
  if (!config) return { state: 'not-configured' }
  try {
    const { isAuthenticated, claims } = await getLogtoContext(config)
    if (!isAuthenticated || !claims) return { state: 'signed-out' }
    const organizationId = firstOrganization(claims)
    if (!organizationId) return { state: 'no-company' }
    const apiToken = await getAccessTokenRSC(config, config.resources[0], organizationId)
    const userName = claims.name ?? claims.username ?? claims.sub
    return { state: 'signed-in', userName, organizationId, apiToken }
  } catch (error) {
    logSignInError('reading the session', error) // a broken cookie or an ended session: sign in again
    return { state: 'signed-out' }
  }
})
