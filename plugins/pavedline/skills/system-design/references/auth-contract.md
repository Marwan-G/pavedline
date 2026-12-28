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
- **Admin console:** never public. Logto shows it to any request that names its host, so the route removes `X-Forwarded-Host` and only the Gateway reaches the pod: keep both, and check it after every change to the route (`curl -H 'X-Forwarded-Host: localhost:3002' <address>/oidc/.well-known/openid-configuration` must still name the public issuer). `kubectl -n logto port-forward deploy/app-logto-logto 3002:3002`, then http://localhost:3002. The first visitor becomes the administrator, so the founder claims it right after the first deploy (sign-in for the test users does not wait for it; a `WAITING.md` item, locally and at step 12).
- **On your machine, sign-in works after the first deploy** of a new product with this starter (it has `scripts/local_signin.py`; an older product does not, and its first auth slice creates these things too). `scripts/deploy_local.sh` runs `scripts/local_signin.py`, which creates the API resource, the web app, the organization role `member`, the webhook, and two test companies with one user each. No administrator account is needed for it. It writes one setup application into Logto's own tables, so it refuses any cluster but this project's local one, and it stops with a clear message when a Logto version changes those tables. The passwords are in the Secret `logto/test-users`. The starter's web app has the sign-in, callback and sign-out routes (`apps/web/app/auth`) and `getSession()` in `apps/web/lib/signin.ts`.
- **First auth slice** adds what the product needs beyond that: its own roles and permissions, sign-up, several companies for one user, membership sync, and mobile. **For staging and production** it creates, by script and not by hand, through the Management API: the API resource (the API's public https address), the web app, the organization roles and the webhook (to the same address). The web app reads `LOGTO_ENDPOINT`, `LOGTO_APP_ID`, `LOGTO_APP_SECRET`, `LOGTO_COOKIE_SECRET` (at least 32 random characters), `APP_BASE_URL` and `API_AUDIENCE`; without them it runs and says that sign-in is not set up. The script's own access comes from a machine-to-machine application; its secret goes to the vault, never to git or the chat.
- **Email:** Logto sends none by itself. Locally its SMTP connector points at Mailpit (`mailpit.fakes.svc.cluster.local:1025`); step 12 needs the founder's mail service.
- **Free-version limits (say them once):** one console administrator, three SAML apps, no email service.
- **Upgrades are ours:** follow Logto's releases, raise the digest in the chart; the PreSync job applies the database changes. Security releases do not wait for the next wave.

## With Clerk

Clerk Organisation = tenant; our `tenants` table keeps the Clerk org id, synced by verified webhooks (`/webhooks/clerk`) · set `AUTH_TENANT_CLAIM=o.id` · roles: Clerk org roles or app permissions · the API verifies each request against Clerk's JWKS · web and mobile sign-in through Clerk's Next.js and Expo SDKs · machine tokens for integrations. Development keys are created at the first auth slice (just in time); production keys at step 12.

Any new service follows ask-before-adding. Logto adds no account, but it is still named with its trade-offs before step 6 copies it.
