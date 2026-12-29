import { createApiClient } from '@app/api-client'
import { term } from '@app/glossary'
import Link from 'next/link'
import { SessionBar } from '@/app/session-bar'
import { apiInternalUrl } from '@/lib/api'
import { getSession } from '@/lib/signin'

// The example's contract has GET /v1/items. The browser never calls the API: this page fetches on the server, with the
// signed-in user's token. The API takes the company from that token, so the page cannot ask for another company's items.
export const dynamic = 'force-dynamic'

async function ItemList() {
  const base = apiInternalUrl()
  if (!base) return <p>The API address is not configured.</p>
  const session = await getSession()
  if (session.state !== 'signed-in') return <p>The list needs a signed-in user of a company.</p>
  const api = createApiClient(base, { headers: { Authorization: `Bearer ${session.apiToken}` } })
  const { data, response } = await api.GET('/v1/items', {})
  if (!data) return <p>The list could not be loaded (the API answered {response.status}).</p>
  if (data.data.length === 0) return <p>There are no items yet.</p>
  return (
    <ul>
      {data.data.map((item) => (
        <li key={item.id}>
          <Link href={`/items/${item.id}`}>{item.name}</Link>: {item.price_minor} {item.currency}
        </li>
      ))}
    </ul>
  )
}

export default function ItemsPage() {
  return (
    <main>
      <h1>{term('items')}</h1>
      <SessionBar />
      <ItemList />
    </main>
  )
}
