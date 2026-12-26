# Auth contract

Ask, do not assume: "Logto (default), or do you need something else?" Say in the same message what the default means: open source (MPL-2.0), runs in the product's own cluster, no fee per user; in return the founder runs it (updates, its database, an email sender). Typical reasons to choose another: a hosted service with nothing to run (Clerk, Logto Cloud); the product already uses Supabase; more than three SAML apps or several console administrators (Logto's paid plan). An alternative is checked on the web against the spec (multi-tenant organisations, roles, SSO, MFA, mobile SDK, Python token verification, webhooks or another sync path, data residency, cost at expected users) with a URL and date per claim; the founder decides; a decision records it. Step 6 passes the answer to `apply_stack.py --auth logto|other`.

Tenancy is written against a small contract, in `docs/architecture/AUTH.md`:

- the tenant and roles come from the **verified token**, never from a request field;
- membership sync (webhooks or the provider's path), verified and idempotent;
- a reconciliation job;
- every provider call behind one wrapper;
- the provider's cost at expected user counts, never designed to a free tier;
- session lifetime (fixed or rolling), cookie scope per origin, which origins accept tokens, and a sign-up abuse limit and sign-in abuse limit (rate limits on both).

Logto and Clerk are supported by the API as shipped (tokens and webhooks); Logto is also deployed by the pack. Another provider is planned per project, not pre-built.

## With Logto (default)

- **Tenant:** a Logto organization; our `tenants.external_id` keeps its id. **Roles:** organization roles; their permissions arrive in the token's `scope`.
- **Token the API accepts:** an organization-level API token: ES384, `aud` = the API resource's identifier, flat claim `organization_id` (the default `AUTH_TENANT_CLAIM`). The web or mobile app gets it from its refresh token with both `resource` and `organization_id`; ask for the scope `urn:logto:scope:organizations`. A plain organization token has another audience and is refused.
- **Membership sync:** webhook to `/webhooks/logto` (`WEBHOOK_LOGTO_SECRET` = the webhook's signing key), events `Organization.*` and `Organization.Membership.Updated`. Its lists stop at 5,000 ids and a delivery can be lost, so the reconciliation job reads the members from Logto's Management API.
- **Web and mobile:** Logto's Next.js and Expo SDKs, the newest version at least two weeks old.
- **Where it runs:** `infra/k8s/apps/logto` (http://auth.localtest.me:8080 locally), with its own database and role on the product's PostgreSQL server, so the same backups cover it. Adding Logto to a database that already exists: run `services/api/db/roles.sql` again, which closes the product database to other roles. `local_secrets.sh` fills in the API's `AUTH_*` values: no account and no key is needed to start.
- **Admin console:** never public. Logto shows it to any request that names its host, so the route removes `X-Forwarded-Host` and only the Gateway reaches the pod: keep both, and check it after every change to the route (`curl -H 'X-Forwarded-Host: localhost:3002' <address>/oidc/.well-known/openid-configuration` must still name the public issuer). `kubectl -n logto port-forward deploy/app-logto-logto 3002:3002`, then http://localhost:3002. The first visitor becomes the administrator: the founder does this right after the first deploy (a `WAITING.md` item, locally and at step 12).
- **First auth slice** creates, by script and not by hand, through the Management API: the API resource (locally `http://api.localtest.me:8080`), the web app, the organization roles and the webhook (locally to `http://app-api-api.api.svc.cluster.local/webhooks/logto`; elsewhere the API's public https address). The script's own access comes from a machine-to-machine application; its secret goes to `.env.local` or the vault, never to git or the chat.
- **Email:** Logto sends none by itself. Locally its SMTP connector points at Mailpit (`mailpit.fakes.svc.cluster.local:1025`); step 12 needs the founder's mail service.
- **Free-version limits (say them once):** one console administrator, three SAML apps, no email service.
- **Upgrades are ours:** follow Logto's releases, raise the digest in the chart; the PreSync job applies the database changes. Security releases do not wait for the next wave.

## With Clerk

Clerk Organisation = tenant; our `tenants` table keeps the Clerk org id, synced by verified webhooks (`/webhooks/clerk`) · set `AUTH_TENANT_CLAIM=o.id` · roles: Clerk org roles or app permissions · the API verifies each request against Clerk's JWKS · web and mobile sign-in through Clerk's Next.js and Expo SDKs · machine tokens for integrations. Development keys are created at the first auth slice (just in time); production keys at step 12.

Any new service follows ask-before-adding. Logto adds no account, but it is still named with its trade-offs before step 6 copies it.
