import { getSession } from '@/lib/signin'

/** Who is signed in, with the link to sign in or out. Plain links: Next.js would load a <Link> before the click. */
export async function SessionBar() {
  const session = await getSession()
  if (session.state === 'not-configured') return <p>Sign-in is not set up.</p>
  if (session.state === 'signed-out')
    return (
      <p>
        <a href="/auth/sign-in">Sign in</a>
      </p>
    )
  return (
    <p>
      {session.state === 'signed-in' ? (
        <>
          Signed in as <strong data-testid="user-name">{session.userName}</strong>.
        </>
      ) : (
        'You are signed in, but you do not belong to a company yet. Ask your administrator to add you.'
      )}{' '}
      <a href="/auth/sign-out">Sign out</a>
    </p>
  )
}
