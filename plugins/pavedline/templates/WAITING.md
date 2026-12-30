# Waiting on you

Only what a person must give. The agent lists an item here the moment it finds one, and removes it only when the founder
says it is done. The kind is one of six:

- `account`: a login, or a setting inside an account only the founder can open
- `money`: a payment, a plan, funds
- `key`: a secret the founder places or rotates
- `approval`: a yes to a named service, an install, a permission or a legal text
- `production`: an apply, a sync or a check on the live system
- `taste`: does it look and read the way the founder wants

A sign-in, a click or a look at a screen of the local product to check that it works is not here: Pavedline does it.

Format, one line per item:

`- Fn · kind · what · where/how · what it unblocks`

Open items are the lines that start with `- F`; the session-start hook prints them.

## Open items


## Examples (indented on purpose: these are not open items)

The integration wave needs two accounts only the founder can create. The agent never creates an account and never sees
a key: the keys go into the gitignored `.env.local`, never into chat, a file in git or a prompt.

    - F7 · production · create the Logto administrator, once, at step 12 · `kubectl -n logto port-forward deploy/app-logto-logto 3002:3002`, open http://localhost:3002 and make the account · unblocks Logto's console on the live system (local sign-in of a new product works without it)
    - F8 · account · only with a hosted provider such as Clerk: create its development instance and its webhook endpoint (the URL tunnel.sh prints plus /webhooks/clerk); copy the keys and the Signing Secret into .env.local (AUTH_ISSUER, AUTH_AUDIENCE, AUTH_JWKS_URL, AUTH_TENANT_CLAIM, WEBHOOK_CLERK_SECRET) and run scripts/local_secrets.sh · unblocks real sign-in and its webhook
    - F9 · account · create the Stripe sandbox · dashboard.stripe.com > Sandboxes > Create (test mode only, no card needed); copy the test secret key into .env.local (STRIPE_SECRET_KEY) · unblocks payment test mode in the integration wave
    - F10 · account · run `stripe login` once (Stripe CLI, browser pairing) and `stripe listen --forward-to http://api.localtest.me:8080/webhooks/stripe`; copy the whsec_... it prints into .env.local as WEBHOOK_STRIPE_SECRET · unblocks Stripe webhooks locally (no tunnel needed)
    - F11 · approval · approve the Cloudflare quick tunnel (free, no account, testing only) · answer yes to the question, then the row goes into SERVICES.md · unblocks tunnel.sh
