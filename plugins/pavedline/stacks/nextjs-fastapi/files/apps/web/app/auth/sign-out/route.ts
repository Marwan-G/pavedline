import LogtoClient from '@logto/next/server-actions'
import { redirect } from 'next/navigation'
import { logSignInError, signInConfig } from '@/lib/signin'

export const dynamic = 'force-dynamic'

export async function GET(request: Request): Promise<never> {
  const config = signInConfig()
  // Another website must not be able to sign our users out.
  if (!config || request.headers.get('sec-fetch-site') === 'cross-site') redirect('/')
  let to = '/'
  try {
    to = await new LogtoClient(config).handleSignOut(`${config.baseUrl}/`)
  } catch (error) {
    logSignInError('signing out', error)
  }
  redirect(to)
}
