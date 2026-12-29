#!/usr/bin/env bash
# Sign in to the LOCAL deployment as the test users and walk through what the product promises, in a real browser.
#
#   scripts/journeys.sh <project> [--only AT-001|companies]
#
# scripts/deploy_local.sh runs it last. Two steps, because a trace records everything the browser sends:
#   1. sign in (playwright.signin.config.ts): knows the passwords, keeps nothing of a failed run, saves a session per user
#   2. the journeys (playwright.journeys.config.ts, apps/web/e2e/journeys/): only the sessions; keeps screenshots, and the
#      trace of a failure, in apps/web/test-results/journeys (not in git; a trace can hold the session of a test user)
# Passwords and sessions are in a private temporary folder that is removed at the end, also after a failure or Ctrl-C.
# Local only: it refuses any other kubeconfig context. The last line is `journeys passed: <n>` (exit 0) or
# `journeys FAILED: <why>` (exit 1); a wrong call or a refusal is exit 2.
# PAVEDLINE_PLAYWRIGHT_DEPS=1 also installs the system packages Chromium needs (a new Linux machine, CI).
set -euo pipefail

usage() { echo "usage: scripts/journeys.sh <project> [--only AT-001|companies]" >&2; exit 2; }
PROJECT="${1:-}"
ONLY=""
[[ "$PROJECT" =~ ^[a-z0-9]([-a-z0-9]{0,40}[a-z0-9])?$ ]] || usage
if [ "$#" -gt 1 ]; then
  [ "$#" -eq 3 ] && [ "$2" = "--only" ] || usage
  ONLY="$3"
  [[ "$ONLY" =~ ^(AT-[0-9]{3,}|companies)$ ]] || usage
fi

CTX="kind-pavedline-${PROJECT}"
NODE="pavedline-${PROJECT}-control-plane"
current="$(kubectl config current-context 2>/dev/null || true)"
if [ "$current" != "$CTX" ]; then
  echo "error: refusing to run: the current kubeconfig context is '${current:-none}', not ${CTX}" >&2; exit 2
fi
if ! kubectl --context "$CTX" get nodes -o name 2>/dev/null | grep -Eq "(^|/)${NODE}$"; then
  echo "error: refusing to run: context ${CTX} does not point at the kind node ${NODE}" >&2; exit 2
fi
# app.localtest.me is this computer: another local product may hold the port, and would get the passwords.
PORT="${PAVEDLINE_GATEWAY_PORT:-8080}"
if ! docker port "$NODE" 30080/tcp 2>/dev/null | grep -Eq ":${PORT}$"; then
  echo "error: refusing to run: port ${PORT} of this computer does not lead to ${NODE}" >&2; exit 2
fi

fail() { echo "journeys FAILED: $1"; exit 1; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
KEPT="apps/web/test-results/journeys"
FILES=""
START="$ONLY"   # how the wanted file names start: AT-001- (never AT-0010-), companies.
case "$ONLY" in AT-*) START="${ONLY}-" ;; companies) START="companies." ;; esac
for f in apps/web/e2e/journeys/"${START}"*spec.ts; do
  if [ -e "$f" ]; then FILES="${FILES}${f##*/}"$'\n'; fi
done
if [ -n "$ONLY" ] && [ -z "$FILES" ]; then fail "there is no apps/web/e2e/journeys/${START}*spec.ts"; fi

command -v node >/dev/null 2>&1 || fail "Node.js is not installed; the browser tests need it (/pavedline:doctor installs it)"
PNPM="$(sed -n 's/.*"packageManager": *"pnpm@\([0-9.]*\).*/\1/p' package.json)"
pnpm() {
  if [ "$(command pnpm --version 2>/dev/null || true)" = "$PNPM" ]; then command pnpm "$@"; else npx --yes "pnpm@${PNPM}" "$@"; fi
}

umask 077
PRIVATE="$(mktemp -d "${TMPDIR:-/tmp}/journeys.XXXXXX")"
trap 'rm -rf "$PRIVATE"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
USERS="$PRIVATE/users.json"
SESSIONS="$PRIVATE/sessions"
REPORT="$PRIVATE/report.json"
mkdir "$SESSIONS"

read -r -d '' USERS_PY <<'PY' || true
import base64, json, sys
text = base64.b64decode(sys.stdin.read()).decode()
if not json.loads(text):
    sys.exit(1)
sys.stdout.write(text)
PY
kubectl --context "$CTX" -n logto get secret test-users -o 'jsonpath={.data.users\.json}' 2>/dev/null \
  | python3 -c "$USERS_PY" > "$USERS" 2>/dev/null \
  || fail "the test users (Secret logto/test-users) could not be read; scripts/deploy_local.sh ${PROJECT} creates them"

pnpm install --frozen-lockfile --filter "@app/web..." || fail "the packages of the web app could not be installed (see above)"
deps=""
if [ "${PAVEDLINE_PLAYWRIGHT_DEPS:-0}" = 1 ]; then deps="--with-deps"; fi
# shellcheck disable=SC2086
pnpm --filter @app/web exec playwright install $deps chromium || fail "the test browser (Chromium) could not be installed (see above)"

# DEBUG and PWDEBUG would make Playwright print what it types.
unset DEBUG PWDEBUG E2E_USERS_FILE
export E2E_BASE_URL="http://app.localtest.me:8080" E2E_SESSION_DIR="$SESSIONS"
E2E_USERS_FILE="$USERS" pnpm --filter @app/web exec playwright test -c playwright.signin.config.ts \
  || fail "signing in as the test users (see above)"
rm -f "$USERS"

if [ -z "$FILES" ]; then
  echo "journeys: sign-in only, no journeys written yet"
  exit 0
fi
rc=0
E2E_REPORT="$REPORT" pnpm --filter @app/web exec playwright test -c playwright.journeys.config.ts ${START:+"journeys/${START}"} || rc=$?

# Playwright calls a skipped test a success, and says nothing about a file without tests. Here every file must have passed.
read -r -d '' REPORT_PY <<'PY' || true
import json, os, sys
path, wanted, rc, kept = sys.argv[1], sys.argv[2].split(), int(sys.argv[3]), sys.argv[4]
try:
    data = json.load(open(path))
except (OSError, ValueError):
    data = {}
good, bad = {}, set()


def walk(suite):
    for spec in suite.get("specs", []):
        name = os.path.basename(spec["file"])
        for test in spec["tests"]:
            if test["status"] == "expected":
                good[name] = good.get(name, 0) + 1
            else:
                bad.add(name)
    for child in suite.get("suites", []):
        walk(child)


for suite in data.get("suites", []):
    walk(suite)
if not good and not bad:
    sys.exit("journeys FAILED: no journey ran (see above)")
bad.update(name for name in wanted if name not in good)
if bad or rc:
    sys.exit("journeys FAILED: %s (screenshots and traces: %s)" % (", ".join(sorted(bad)) or "see above", kept))
print("journeys passed: %d" % sum(good.values()))
PY
python3 -c "$REPORT_PY" "$REPORT" "$FILES" "$rc" "$KEPT" 2>&1
