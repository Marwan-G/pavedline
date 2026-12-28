import LogtoClient from '@logto/next/server-actions'
import { redirect } from 'next/navigation'
import { logSignInError, signInConfig } from '@/lib/signin'

export const dynamic = 'force-dynamic'

export async function GET(): Promise<never> {
  const config = signInConfig()
  if (!config) redirect('/')
  let to = '/auth/failed'
  try {
    const redirectUri = `${config.baseUrl}/auth/callback`
    to = (await new LogtoClient(config).handleSignIn({ redirectUri })).url
  } catch (error) {
    logSignInError('starting', error)
  }
  redirect(to)
}
