import LogtoClient from '@logto/next/server-actions'
import { redirect } from 'next/navigation'
import { logSignInError, signInConfig } from '@/lib/signin'

export const dynamic = 'force-dynamic'

/** Another website must not be able to sign our users out. Browsers name the source of a request in Sec-Fetch-Site, but not
 * over plain http (your machine): there the Referer has to be ours. So on your machine a
 * typed or bookmarked /auth/sign-out only goes home: use the link on the page. */
function isOurs(request: Request, baseUrl: string): boolean {
  const site = request.headers.get('sec-fetch-site')
  if (site) return site === 'same-origin' || site === 'none'
  const referer = request.headers.get('referer') ?? ''
  return URL.canParse(referer) && new URL(referer).origin === new URL(baseUrl).origin
}

export async function GET(request: Request): Promise<never> {
  const config = signInConfig()
  if (!config || !isOurs(request, config.baseUrl)) redirect('/')
  let to = '/'
  try {
    to = await new LogtoClient(config).handleSignOut(`${config.baseUrl}/`)
  } catch (error) {
    logSignInError('signing out', error)
  }
  redirect(to)
}
