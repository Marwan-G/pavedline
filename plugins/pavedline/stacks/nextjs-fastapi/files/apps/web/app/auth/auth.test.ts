import { beforeEach, describe, expect, it, vi } from 'vitest'

const client = vi.hoisted(() => ({
  handleSignIn: vi.fn(),
  handleSignInCallback: vi.fn(),
  handleSignOut: vi.fn(),
}))
const sdk = vi.hoisted(() => ({ getLogtoContext: vi.fn(), getAccessToken: vi.fn() }))
vi.mock('server-only', () => ({}))
vi.mock('@logto/next/server-actions', () => ({
  ...sdk,
  default: class {
    handleSignIn = client.handleSignIn
    handleSignInCallback = client.handleSignInCallback
    handleSignOut = client.handleSignOut
  },
}))
vi.mock('next/navigation', () => ({
  redirect: (to: string) => {
    throw new Error(`redirect:${to}`)
  },
}))

import { GET as callback } from './callback/route'
import { GET as signIn } from './sign-in/route'
import { GET as signOut } from './sign-out/route'

const app = 'http://app.localtest.me:8080'

beforeEach(() => {
  vi.resetAllMocks()
  vi.unstubAllEnvs()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubEnv('LOGTO_ENDPOINT', 'http://auth.localtest.me:8080')
  vi.stubEnv('LOGTO_APP_ID', 'app')
  vi.stubEnv('LOGTO_APP_SECRET', 'secret')
  vi.stubEnv('LOGTO_COOKIE_SECRET', 'c'.repeat(64))
  vi.stubEnv('APP_BASE_URL', app)
  vi.stubEnv('API_AUDIENCE', 'http://api.localtest.me:8080')
  client.handleSignIn.mockResolvedValue({ url: 'http://auth.localtest.me:8080/oidc/auth?x' })
  client.handleSignOut.mockResolvedValue('http://auth.localtest.me:8080/oidc/session/end')
  sdk.getLogtoContext.mockResolvedValue({
    isAuthenticated: true,
    claims: { sub: 'u', organizations: ['org-a'] },
  })
})

describe('/auth/sign-in', () => {
  it('goes to Logto and back to our own address', async () => {
    await expect(signIn()).rejects.toThrow('redirect:http://auth.localtest.me:8080/oidc/auth?x')
    expect(client.handleSignIn).toHaveBeenCalledWith({ redirectUri: `${app}/auth/callback` })
  })
  it('goes home with a message when Logto cannot be reached', async () => {
    client.handleSignIn.mockRejectedValue(new Error('down'))
    await expect(signIn()).rejects.toThrow('redirect:/auth/failed')
  })
  it('goes home when sign-in is not set up', async () => {
    vi.stubEnv('LOGTO_APP_ID', '')
    await expect(signIn()).rejects.toThrow('redirect:/')
    expect(client.handleSignIn).not.toHaveBeenCalled()
  })
})

describe('/auth/callback', () => {
  it('uses our own address, never the one in the request, and then goes home', async () => {
    const req = new Request('http://evil.example/auth/callback?code=a&state=b&next=http://evil')
    await expect(callback(req)).rejects.toThrow(/^redirect:\/$/)
    expect(client.handleSignInCallback).toHaveBeenCalledWith(
      `${app}/auth/callback?code=a&state=b&next=http://evil`,
    )
  })
  it('saves the API token of the company in the session', async () => {
    await expect(callback(new Request(`${app}/auth/callback?code=a`))).rejects.toThrow()
    expect(sdk.getAccessToken).toHaveBeenCalledWith(
      expect.anything(),
      'http://api.localtest.me:8080',
      'org-a',
    )
  })
  it('is signed in even when the API token cannot be fetched yet', async () => {
    sdk.getAccessToken.mockRejectedValue(new Error('down'))
    await expect(callback(new Request(`${app}/auth/callback?code=a`))).rejects.toThrow(
      /^redirect:\/$/,
    )
  })
  it('goes home with a message when the answer is not valid', async () => {
    client.handleSignInCallback.mockRejectedValue(new Error('state mismatch'))
    await expect(callback(new Request(`${app}/auth/callback?code=a`))).rejects.toThrow(
      'redirect:/auth/failed',
    )
  })
})

describe('/auth/sign-out', () => {
  const from = (headers: Record<string, string>) => new Request(`${app}/auth/sign-out`, { headers })
  // Over plain http (your machine) browsers send no Sec-Fetch-Site: there the Referer decides.
  it.each<Record<string, string>>([
    { 'sec-fetch-site': 'same-origin' },
    { 'sec-fetch-site': 'none' },
    { referer: `${app}/items` },
  ])('ends the session at Logto for our own page: %j', async (headers) => {
    await expect(signOut(from(headers))).rejects.toThrow('/oidc/session/end')
    expect(client.handleSignOut).toHaveBeenCalledWith(`${app}/`)
  })
  it.each<Record<string, string>>([
    { 'sec-fetch-site': 'cross-site' },
    { 'sec-fetch-site': 'same-site' },
    { 'sec-fetch-site': 'cross-site', referer: `${app}/` },
    { referer: 'http://evil.localtest.me:8080/' },
    { referer: 'not an address' },
    {},
  ])('ignores a request that may come from another website: %j', async (headers) => {
    await expect(signOut(from(headers))).rejects.toThrow(/^redirect:\/$/)
    expect(client.handleSignOut).not.toHaveBeenCalled()
  })
})
