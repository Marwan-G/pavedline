# Add self-testing to a product that is already started

For the slice that the intent `self-testing` asks for. It brings the starter's sign-in and browser tests into a product made with an older Pavedline: a web app, the API, Logto and `scripts/deploy_local.sh`. Work in the slice's own worktree. Nothing of the product is thrown away: where both sides changed a file, the product's lines stay.

A web app that already signs people in keeps its own sign-in. See section 5 before you copy anything.

## 1. Make a fresh copy to take from

With the product's own values from its decisions (surfaces, tenancy, database major, name, GitHub repository):

```
mktemp -d        # note the path: it is <fresh> below
python3 <plugin>/scripts/apply_stack.py --target <fresh> --pack nextjs-fastapi --surfaces <e.g. api,web> --tenancy <multi|single> --auth logto --name <slug> --github-repo <OWNER/REPO> --postgres-major <N>
```

`<plugin>` is the folder of the installed Pavedline. Then find what is the product's own, so that you never guess:

- `git log --diff-filter=A --format=%h -- scripts/deploy_local.sh | tail -1` prints the commit that brought the starter in: `<start>`.
- `git diff <start> -- <file>` shows what the product changed since. Those lines stay.
- `git diff --no-index <file> <fresh>/<file>` shows what the new starter has.

## 2. Copy what the product does not have

Copy with `cp -Rp`, which keeps `scripts/journeys.sh` executable. If one of these exists in the product, stop and compare it: it is the product's.

- `apps/web/app/auth`
- `apps/web/app/session-bar.tsx`
- `apps/web/lib/signin.ts`
- `apps/web/lib/signin.test.ts`
- `apps/web/playwright.signin.config.ts`
- `apps/web/e2e/signin.ts`
- `apps/web/e2e/signin.cluster.spec.ts`
- `apps/web/e2e/session.cluster.spec.ts`
- `apps/web/e2e/journeys`
- `apps/web/playwright.journeys.config.ts`
- `scripts/journeys.sh`
- `scripts/local_signin.py`

## 3. Merge what both have

In each file take the new parts of the fresh copy, and keep every line the product changed since `<start>` (a version, a host name, a limit). An older starter line is replaced.

Lines marked (own sign-in: skip) are not for a product that keeps its own sign-in, section 5.

- `apps/web/package.json`: (own sign-in: skip) the dependency `@logto/next`
- `pnpm-workspace.yaml`: the security overrides; with a mobile app also `minimumReleaseAgeExclude`
- `pnpm-lock.yaml`: never by hand; `pnpm install` in section 4 writes it
- `apps/web/app/page.tsx`: (own sign-in: skip) the session bar with the "Sign in" link, on the product's own start page, under its title
- `apps/web/playwright.config.ts`: `testIgnore` for the tests that need a deployed app
- `apps/web/vitest.config.ts`: the `@` alias
- `infra/k8s/apps/api/values-local.yaml`: the Secret `api-webhook-logto`, before `api-webhooks`
- `infra/k8s/apps/web/values-local.yaml`: (own sign-in: skip) the Secret `web-signin` and the three addresses
- `infra/k8s/apps/web/values.yaml`: a comment only
- `scripts/deploy_local.sh`: the sign-in setup, the journeys at the end, the verdict line
- `scripts/local_secrets.sh`: the namespace of the web app
- `.env.local.example`: the note on the webhook key
- `.github/workflows/e2e-local.yml`: move the step that installs Chromium to before the cluster is created (it must be there once), and add `scripts/journeys.sh` to both lists of paths

Three documents change too. `RUN.md`: the parts "Sign-in on your machine" and "The journeys", where the fresh copy has them, and the comment on `web_boundary_check.py`. `docs/architecture/STACK-SOURCES.md`: the rows of the new packages. `.github/pull_request_template.md`: the `Post-deploy check:` line.

If `<start>` already held the product's own changes, they do not show as such: before the commit, show the user the whole diff of the files in this section.

## 4. Check, then deploy

In this order, and stop at the first that fails: `pnpm install`, then `pnpm install --frozen-lockfile`; `pnpm -r typecheck`; `pnpm -r lint`; `pnpm -r test`; `python3 scripts/web_boundary_check.py`; `pnpm --filter @app/web build`; `pnpm --filter @app/web e2e`. Then `scripts/deploy_local.sh <project>` (the name in the cluster's context, `kind-pavedline-<project>`): it creates two test companies with one user each and ends with the browser tests. The last line starts with `verified (local)` and ends with `sign-in tested, no browser tests written yet`.

## 5. A product that keeps its own sign-in

Do not copy `apps/web/app/auth`, `apps/web/app/session-bar.tsx`, `apps/web/lib/signin.ts` or its test, and add no `@logto/next`. Copy the rest. Then make the tests fit the product: `apps/web/e2e/signin.ts` clicks "Sign in" on the start page and fills in Logto's page, so change the first step to the product's own; the two `*.cluster.spec.ts` files look at the starter's pages, so point them at the product's. `scripts/local_signin.py` registers `/auth/callback` in Logto and writes the Secret `web-signin`: if the product uses another address or other variable names, change them in the script and in `values-local.yaml`. Never weaken a check to make it pass.

## 6. Write the journeys

One for each `AT-` test on a web screen that is already merged: `apps/web/e2e/journeys/AT-001-<short-name>.spec.ts`, by the builder's rule 4, and `companies.spec.ts` when the product has several companies (each test user sees only their own). A test without a screen gets `No journey: AT-004 (<reason>)` under the slice that lists it in `Tests:`, also in the plan of an earlier wave. `python3 <plugin>/scripts/plan_graph.py journeys` lists the ones still missing. The slice names old tests it covers as `Re-tests:`; only a test that is new in the spec goes under `Tests:`.

The slice is done when the deploy ends with `browser tests passed`.
