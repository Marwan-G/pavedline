import { createApiClient } from '@app/api-client'
import { notFound } from 'next/navigation'
import { SessionBar } from '@/app/session-bar'
import { apiInternalUrl } from '@/lib/api'
import { getSession } from '@/lib/signin'

export const dynamic = 'force-dynamic'

async function ItemDetails({ id }: { id: string }) {
  const base = apiInternalUrl()
  if (!base) return <h1>The API address is not configured.</h1>
  const session = await getSession()
  if (session.state !== 'signed-in') return <h1>An item needs a signed-in user of a company.</h1>
  const api = createApiClient(base, { headers: { Authorization: `Bearer ${session.apiToken}` } })
  const { data, response } = await api.GET('/v1/items/{item_id}', {
    params: { path: { item_id: id } },
  })
  // Another company's item looks exactly like one that does not exist; so does an address that is no id (422).
  if (response.status === 404 || response.status === 422) notFound()
  if (!data) return <h1>The item could not be loaded (the API answered {response.status}).</h1>
  return (
    <>
      <h1>{data.data.name}</h1>
      <p>
        {data.data.price_minor} {data.data.currency}
      </p>
    </>
  )
}

export default async function ItemPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  return (
    <main>
      <ItemDetails id={id} />
      <SessionBar />
    </main>
  )
}
