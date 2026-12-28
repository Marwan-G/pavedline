import LogtoClient, { getAccessToken, getLogtoContext } from '@logto/next/server-actions'
import { redirect } from 'next/navigation'
import { firstOrganization, logSignInError, type SignInConfig, signInConfig } from '@/lib/signin'

export const dynamic = 'force-dynamic'

/** Fetch the company's API token now: only a route may save it in the session cookie, a page may not. The user is signed
 * in already, so a failure here is only logged: the page asks for the token again. */
async function saveApiToken(config: SignInConfig): Promise<void> {
  try {
    const { claims } = await getLogtoContext(config)
    const organizationId = firstOrganization(claims)
    if (organizationId) await getAccessToken(config, config.resources[0], organizationId)
  } catch (error) {
    logSignInError('the API token', error)
  }
}

export async function GET(request: Request): Promise<never> {
  const config = signInConfig()
  if (!config) redirect('/')
  let to = '/'
  try {
    // Our own address, never the request's: behind the Gateway the request names the pod, and a caller can name anything.
    const answer = `${config.baseUrl}/auth/callback${new URL(request.url).search}`
    await new LogtoClient(config).handleSignInCallback(answer)
  } catch (error) {
    logSignInError('the answer from Logto', error)
    to = '/auth/failed'
  }
  if (to === '/') await saveApiToken(config)
  redirect(to) // always home: the request never chooses where to go
}
