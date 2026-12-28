# Waiting on you

Every step only the founder can take: logins, dashboard clicks, funds, accounts, approvals of a named service,
rotations, a "go". The agent lists an item here the moment it finds one, and removes it only when the founder says it
is done.

Format, one line per item:

`- Fn · what · where/how · what it unblocks`

Open items are the lines that start with `- F`; the session-start hook prints them.

## Open items


## Examples (indented on purpose: these are not open items)

The integration wave needs two accounts only the founder can create. The agent never creates an account and never sees
a key: the keys go into the gitignored `.env.local`, never into chat, a file in git or a prompt.

    - F7 · create the Logto administrator · right after the first local deploy: `kubectl -n logto port-forward deploy/app-logto-logto 3002:3002`, open http://localhost:3002 and make the account (it stays on your machine); do the same once at step 12 · unblocks Logto's console (a new product's test users can sign in without it)
    - F8 · only with a hosted provider such as Clerk: create its development instance and its webhook endpoint (the URL tunnel.sh prints plus /webhooks/clerk); copy the keys and the Signing Secret into .env.local (AUTH_ISSUER, AUTH_AUDIENCE, AUTH_JWKS_URL, AUTH_TENANT_CLAIM, WEBHOOK_CLERK_SECRET) and run scripts/local_secrets.sh · unblocks real sign-in and its webhook
    - F9 · create the Stripe sandbox · dashboard.stripe.com > Sandboxes > Create (test mode only, no card needed); copy the test secret key into .env.local (STRIPE_SECRET_KEY) · unblocks payment test mode in the integration wave
    - F10 · run `stripe login` once (Stripe CLI, browser pairing) and `stripe listen --forward-to http://api.localtest.me:8080/webhooks/stripe`; copy the whsec_... it prints into .env.local as WEBHOOK_STRIPE_SECRET · unblocks Stripe webhooks locally (no tunnel needed)
    - F11 · approve the Cloudflare quick tunnel (free, no account, testing only) · answer yes to the question, then the row goes into SERVICES.md · unblocks tunnel.sh
