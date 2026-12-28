import { beforeEach, describe, expect, it, vi } from 'vitest'

const sdk = vi.hoisted(() => ({
  getLogtoContext: vi.fn(),
  getAccessTokenRSC: vi.fn(),
}))
vi.mock('server-only', () => ({}))
vi.mock('@logto/next/server-actions', () => sdk)

import { getSession, signInConfig } from './signin'

const fake = 'f'.repeat(64)
const env = {
  LOGTO_ENDPOINT: 'http://auth.localtest.me:8080',
  LOGTO_APP_ID: 'app',
  LOGTO_APP_SECRET: fake,
  LOGTO_COOKIE_SECRET: fake,
  APP_BASE_URL: 'http://app.localtest.me:8080',
  API_AUDIENCE: 'http://api.localtest.me:8080',
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.unstubAllEnvs()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  for (const [k, v] of Object.entries(env)) vi.stubEnv(k, v)
  sdk.getLogtoContext.mockResolvedValue({
    isAuthenticated: true,
    claims: { sub: 'u1', username: 'test_a_member', organizations: ['org-a', 'org-b'] },
  })
  sdk.getAccessTokenRSC.mockResolvedValue('token')
})

describe('signInConfig', () => {
  it.each(Object.keys(env))('is null when %s is missing or empty', (key) => {
    expect(signInConfig({ ...env, [key]: undefined })).toBeNull()
    expect(signInConfig({ ...env, [key]: '' })).toBeNull()
  })
  it('asks for the API and the companies of the user', () => {
    const config = signInConfig(env)
    expect(config?.resources).toEqual([env.API_AUDIENCE])
    expect(config?.scopes).toContain('urn:logto:scope:organizations')
  })
  it('sends the cookie only over https when the app is on https', () => {
    expect(signInConfig(env)?.cookieSecure).toBe(false)
    expect(signInConfig({ ...env, APP_BASE_URL: 'https://app.example.com' })?.cookieSecure).toBe(
      true,
    )
  })
})

describe('getSession', () => {
  it('is not configured without the values', async () => {
    vi.stubEnv('LOGTO_APP_SECRET', '')
    expect(await getSession()).toEqual({ state: 'not-configured' })
  })
  it('is signed out without a session', async () => {
    sdk.getLogtoContext.mockResolvedValue({ isAuthenticated: false })
    expect(await getSession()).toEqual({ state: 'signed-out' })
  })
  it('says so when the user belongs to no company', async () => {
    sdk.getLogtoContext.mockResolvedValue({ isAuthenticated: true, claims: { sub: 'u1' } })
    expect(await getSession()).toEqual({ state: 'no-company' })
    expect(sdk.getAccessTokenRSC).not.toHaveBeenCalled()
  })
  it('gets an API token for the first company of the user', async () => {
    expect(await getSession()).toEqual({
      state: 'signed-in',
      userName: 'test_a_member',
      organizationId: 'org-a',
      apiToken: 'token',
    })
    expect(sdk.getAccessTokenRSC).toHaveBeenCalledWith(expect.anything(), env.API_AUDIENCE, 'org-a')
  })
  it('is signed out when the cookie is broken or the session has ended', async () => {
    sdk.getLogtoContext.mockRejectedValueOnce(new Error('bad cookie'))
    expect(await getSession()).toEqual({ state: 'signed-out' })
    sdk.getAccessTokenRSC.mockRejectedValueOnce(new Error('invalid_grant'))
    expect(await getSession()).toEqual({ state: 'signed-out' })
  })
})
