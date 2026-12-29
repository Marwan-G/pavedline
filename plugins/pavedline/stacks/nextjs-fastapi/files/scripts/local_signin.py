#!/usr/bin/env python3
"""Prepare sign-in on the LOCAL kind cluster kind-pavedline-<project>: no person, no administrator account.

    python3 scripts/local_signin.py <project> identity   # when Logto runs
    python3 scripts/local_signin.py <project> tenants    # after the API's database migrations
    python3 scripts/local_signin.py <project> restart    # last: apps that still run with older sign-in values

`identity` gives itself access to Logto's Management API (one machine-to-machine application, written
into Logto's own tables because Logto has no other way without its console), then creates through that
API: the API resource, the web app, the organization role `member`, two test companies with one user
each, and the webhook to the API. `tenants` adds the two companies to the product's `tenants` table.
scripts/deploy_local.sh runs all three. Safe to repeat: what exists is kept, and a run that stopped halfway is
finished.

It writes these Secrets, in the local cluster only, and never prints a value:
    logto/signin-setup       M2M_ID, M2M_SECRET           this script's own access
    logto/test-users         users.json                   the test users and their passwords
    web/web-signin           LOGTO_APP_ID, LOGTO_APP_SECRET, LOGTO_COOKIE_SECRET
    api/api-webhook-logto    WEBHOOK_LOGTO_SECRET         (.env.local wins when it sets one)

Kind only: it refuses any other context before it changes anything. Exit 0 done, 1 failed or refused, 2 usage.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import pathlib
import re
import secrets
import select
import subprocess
import sys
import tempfile
import time
from typing import Any, NoReturn
from urllib.parse import quote, urlencode

LOGTO_VERSION = "1.47.0"
ROOT = pathlib.Path(__file__).resolve().parent.parent
LOGTO_HOST = "auth.localtest.me:8080"
API_RESOURCE = "http://api.localtest.me:8080"
# pavedline-begin: web
WEB_URL = "http://app.localtest.me:8080"
# pavedline-end
WEBHOOK_URL = "http://app-api-api.api.svc.cluster.local/webhooks/logto"
MANAGEMENT_API = "https://default.logto.app/api"
SETUP_APP_ID = "pavedlinelocalsetup"
ROLE = "member"
TEST_USERS = (("test_a_member", "Test company A"), ("test_b_member", "Test company B"))
PAGE_SIZE = 100
MAX_MESSAGE = 600
RESTART = "pavedline/restart"
READERS = {("web", "web-signin"): "app-web-web", ("api", "api-webhook-logto"): "app-api-api"}
SAFE = re.compile(r"[A-Za-z0-9_-]{1,64}")

FIND_ROLE_SQL = f"""
select r.id from roles r
  join roles_scopes rs on rs.role_id = r.id
  join scopes s on s.id = rs.scope_id
  join resources x on x.id = s.resource_id
 where r.tenant_id = 'default' and r.type = 'MachineToMachine' and s.name = 'all'
   and x.indicator = '{MANAGEMENT_API}'
 order by r.id limit 1;
"""

GRANT_SQL = """
\\set aid '{app}'
\\set sec '{secret}'
\\set internal '{internal}'
\\set link '{link}'
\\set management_role '{role}'
begin;
insert into applications (tenant_id, id, name, secret, description, type, oidc_client_metadata)
 values ('default', :'aid', 'Pavedline local setup', :'internal',
         'Made by scripts/local_signin.py. Local only.',
         'MachineToMachine', '{{"redirectUris": [], "postLogoutRedirectUris": []}}')
 on conflict (id) do nothing;
insert into application_secrets (tenant_id, application_id, name, value)
 values ('default', :'aid', 'Default secret', :'sec')
 on conflict (tenant_id, application_id, name) do update set value = excluded.value;
insert into applications_roles (tenant_id, id, application_id, role_id)
 values ('default', :'link', :'aid', :'management_role')
 on conflict (tenant_id, application_id, role_id) do nothing;
commit;
"""

hidden: list[str] = []  # every secret value this run has seen; `fail` removes them from any message


def hide(value: str) -> str:
    if value:
        hidden.append(value)
    return value


def fail(message: str) -> NoReturn:
    for value in sorted(hidden, key=len, reverse=True):
        message = message.replace(value, "***")
    print(f"error: {message[:MAX_MESSAGE]}", file=sys.stderr)  # cut only after the values are gone
    sys.exit(1)


class Kube:
    def __init__(self, project: str) -> None:
        self.context = f"kind-pavedline-{project}"
        node = f"pavedline-{project}-control-plane"
        if self.context not in self._run(["config", "get-contexts", "-o", "name"]).stdout.split():
            fail(f"refusing to run: there is no kubeconfig context {self.context}")
        nodes = self._run(["--context", self.context, "get", "nodes", "-o", "name"]).stdout.split()
        if f"node/{node}" not in nodes:
            fail(f"refusing to run: context {self.context} does not point at the kind node {node}")

    @staticmethod
    def _run(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        try:
            cmd = ["kubectl", *args]
            return subprocess.run(cmd, input=stdin, capture_output=True, text=True, check=False)  # noqa: S603
        except OSError as exc:
            fail(f"kubectl cannot run: {exc}")

    def run(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        return self._run(["--context", self.context, *args], stdin)

    def secret(self, namespace: str, name: str) -> dict[str, str]:
        """The Secret's values, or {} when it does not exist. Any other error stops: nothing is replaced."""
        r = self.run("-n", namespace, "get", "secret", name, "-o", "json")
        if r.returncode != 0:
            if "NotFound" in r.stderr:
                return {}
            fail(f"could not read Secret {namespace}/{name}: {r.stderr.strip()}")
        data: dict[str, str] = json.loads(r.stdout).get("data") or {}
        return {k: hide(base64.b64decode(v).decode()) for k, v in data.items()}

    def runs(self, namespace: str, deployment: str) -> bool:
        r = self.run("-n", namespace, "get", "deployment", deployment, "--ignore-not-found", "-o", "name")
        if r.returncode != 0:
            fail(f"could not read deployment {namespace}/{deployment}: {r.stderr.strip()}")
        return bool(r.stdout.strip())

    def save_secret(self, namespace: str, name: str, values: dict[str, str], reader: str = "") -> None:
        """`reader` is the deployment that reads this Secret. A pod reads it only when it starts, so when the
        reader runs already, the Secret carries a mark until `restart` is done: a later run finds it again."""
        if self.secret(namespace, name) == values:
            return
        data = {k: base64.b64encode(hide(v).encode()).decode() for k, v in values.items()}
        for encoded in data.values():
            hide(encoded)
        meta: dict[str, Any] = {"name": name, "namespace": namespace}
        if reader and self.runs(namespace, reader):
            meta["annotations"] = {RESTART: "needed"}
        manifest = {"apiVersion": "v1", "kind": "Secret", "metadata": meta, "type": "Opaque", "data": data}
        args = ("apply", "--server-side", "--force-conflicts", "-f", "-")
        r = self.run(*args, stdin=json.dumps(manifest))
        if r.returncode != 0:
            fail(f"could not write Secret {namespace}/{name}: {r.stderr.strip()}")

    def sql(self, database: str, role: str, login: str, text: str) -> subprocess.CompletedProcess[str]:
        """Run SQL in the primary database pod as `role`, never as superuser. `login` names the Secret that
        holds the role's password. The password (the first line) and the text travel on stdin, so no value is
        ever an argument."""
        password = self.secret("postgres", login).get("password", "")
        if not SAFE.fullmatch(password):
            fail(f"Secret postgres/{login} has no password this script can use (letters, digits, - and _)")
        selector = "cnpg.io/cluster=db,cnpg.io/instanceRole=primary"
        path = "jsonpath={.items[0].metadata.name}"
        pod = self.run("-n", "postgres", "get", "pods", "-l", selector, "-o", path).stdout.strip()
        if not pod:
            fail("the database's primary pod was not found in namespace postgres")
        shell = ("sh", "-c", 'read -r PGPASSWORD; export PGPASSWORD; exec psql "$@"', "psql")
        psql = (
            "-X",
            "-q",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            "127.0.0.1",
            "-U",
            role,
            "-d",
            database,
        )
        args = ("-n", "postgres", "exec", "-i", pod, "-c", "postgres", "--", *shell, *psql)
        return self.run(*args, stdin=f"{password}\n{text}")


class Forward:
    """A local port that leads to this cluster's own pod, whatever else runs on this computer. kubectl closes
    it when the pod is replaced or does not listen yet, and then any program may take the port: so ask for it
    before each use.
    """

    def __init__(self, kube: Kube, namespace: str, deployment: str, port: int) -> None:
        where = ("--context", kube.context, "-n", namespace, "port-forward", "--address", "127.0.0.1")
        self.cmd = ["kubectl", *where, f"deployment/{deployment}", f":{port}"]
        self.process: subprocess.Popen[str] | None = None
        self.local = 0

    def __enter__(self) -> Forward:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self.process is not None:
            self.process.terminate()
            self.process.communicate()
            self.process = None

    def port(self) -> int:
        """Open now; opened again when it was closed."""
        if self.process is not None and self.process.poll() is None:
            return self.local
        self.close()
        with tempfile.TemporaryFile("w+") as errors:
            p = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=errors, text=True)  # noqa: S603
            self.process = p
            line = p.stdout.readline() if p.stdout and select.select([p.stdout], [], [], 20)[0] else ""
            match = re.match(r"Forwarding from 127\.0\.0\.1:(\d+) ->", line)
            if not match:
                self.close()
                errors.seek(0)
                raise ConnectionError(errors.read().strip() or "kubectl port-forward did not start")
        self.local = int(match.group(1))
        return self.local


class Logto:
    """Logto in this cluster, by the host name the browser uses."""

    def __init__(self, forward: Forward) -> None:
        self.forward = forward
        self.wait = float(os.environ.get("PAVEDLINE_SIGNIN_WAIT", "90"))
        self.token = ""

    def _send(self, method: str, path: str, body: str | None, headers: dict[str, str]) -> tuple[int, str]:
        conn = http.client.HTTPConnection("127.0.0.1", self.forward.port(), timeout=20)
        try:
            conn.request(method, path, body=body, headers={"Host": LOGTO_HOST, **headers})
            res = conn.getresponse()
            return res.status, res.read().decode(errors="replace")
        finally:
            conn.close()

    def sign_in(self, app_id: str, secret: str) -> None:
        basic = hide(base64.b64encode(f"{app_id}:{secret}".encode()).decode())
        form = urlencode({"grant_type": "client_credentials", "resource": MANAGEMENT_API, "scope": "all"})
        headers = {"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"}
        deadline = time.monotonic() + self.wait
        while True:  # right after a deploy the pod may still be starting
            try:
                status, text = self._send("POST", "/oidc/token", form, headers)
            except (OSError, http.client.HTTPException) as exc:
                status, text = 0, f"{type(exc).__name__}: {exc}"
                self.forward.close()  # kubectl may still hold on to a pod that is gone
            if status == 200:
                self.token = hide(json.loads(text)["access_token"])
                return
            if time.monotonic() >= deadline:
                fail(f"Logto gave no Management API token, is it running? ({status or text})")
            time.sleep(2)

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        try:
            status, text = self._send(method, "/api" + path, json.dumps(body) if body else None, headers)
        except (OSError, http.client.HTTPException) as exc:
            fail(f"Logto: {method} {path}: {type(exc).__name__}: {exc}")
        if not 200 <= status < 300:
            fail(f"Logto: {method} {path} answered {status}: {text}")
        return json.loads(text) if text else None

    def all(self, path: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        page = 1
        while True:
            items: list[dict[str, Any]] = self.call("GET", f"{path}?page={page}&page_size={PAGE_SIZE}")
            found += items
            if len(items) < PAGE_SIZE:
                return found
            page += 1

    def find(self, path: str, key: str, value: str) -> dict[str, Any] | None:
        return next((item for item in self.all(path) if item.get(key) == value), None)

    def ensure(self, path: str, key: str, body: dict[str, Any]) -> dict[str, Any]:
        """The object with this exact name; created when missing."""
        return self.find(path, key, body[key]) or self.call("POST", path, body)


def management_access(kube: Kube, logto: Logto) -> None:
    found = kube.sql("logto", "logto_owner", "db-logto", FIND_ROLE_SQL)
    role = found.stdout.strip()
    if found.returncode != 0 or not SAFE.fullmatch(role):
        fail(
            f"Logto's database is not what this script knows (checked with Logto {LOGTO_VERSION}): no role"
            f" with full Management API access was found. Nothing was changed. {found.stderr.strip()}"
        )
    secret = kube.secret("logto", "signin-setup").get("M2M_SECRET", "")
    if not SAFE.fullmatch(secret):
        secret = secrets.token_hex(16)
    # Saved first: a run that stops after the insert finds the same secret again.
    kube.save_secret("logto", "signin-setup", {"M2M_ID": SETUP_APP_ID, "M2M_SECRET": secret})
    internal, link = hide(secrets.token_hex(16)), secrets.token_hex(10)
    granted = kube.sql(
        "logto",
        "logto_owner",
        "db-logto",
        GRANT_SQL.format(app=SETUP_APP_ID, secret=secret, internal=internal, link=link, role=role),
    )
    if granted.returncode != 0:
        fail(
            f"Logto's database refused the setup application (checked with Logto {LOGTO_VERSION}):"
            f" {granted.stderr.strip()}"
        )
    logto.sign_in(SETUP_APP_ID, secret)


# pavedline-begin: web
def web_app(kube: Kube, logto: Logto) -> None:
    metadata = {"redirectUris": [f"{WEB_URL}/auth/callback"], "postLogoutRedirectUris": [f"{WEB_URL}/"]}
    app = logto.ensure(
        "/applications", "name", {"name": "web", "type": "Traditional", "oidcClientMetadata": metadata}
    )
    path = f"/applications/{quote(app['id'])}/secrets"
    keys: list[dict[str, Any]] = logto.call("GET", path)
    key = keys[0] if keys else logto.call("POST", path, {"name": "Default secret"})
    cookie = kube.secret("web", "web-signin").get("LOGTO_COOKIE_SECRET") or secrets.token_hex(32)
    values = {
        "LOGTO_APP_ID": app["id"],
        "LOGTO_APP_SECRET": key["value"],
        "LOGTO_COOKIE_SECRET": cookie,
    }
    kube.save_secret("web", "web-signin", values, reader=READERS["web", "web-signin"])


# pavedline-end
def test_users(kube: Kube, logto: Logto) -> None:
    role = logto.ensure(
        "/organization-roles",
        "name",
        {"name": ROLE, "description": "A member of the company", "type": "User"},
    )
    stored = json.loads(kube.secret("logto", "test-users").get("users.json", "[]"))
    passwords = {u["username"]: hide(u["password"]) for u in stored}
    users: list[dict[str, str]] = []
    for username, company in TEST_USERS:
        org = logto.ensure("/organizations", "name", {"name": company})
        user = logto.find("/users", "username", username)
        password = passwords.get(username) or hide(secrets.token_urlsafe(18) + "aA1!")
        if user is None:
            user = logto.call(
                "POST", "/users", {"username": username, "name": username, "password": password}
            )
        elif username not in passwords:  # its password was lost: give it a new one
            logto.call("PATCH", f"/users/{quote(user['id'])}/password", {"password": password})
        members = f"/organizations/{quote(org['id'])}/users"
        if not logto.find(members, "id", user["id"]):
            logto.call("POST", members, {"userIds": [user["id"]]})
        roles = f"{members}/{quote(user['id'])}/roles"
        if not logto.find(roles, "id", role["id"]):
            logto.call("POST", roles, {"organizationRoleIds": [role["id"]]})
        users.append(
            {"username": username, "password": password, "company": company, "organization_id": org["id"]}
        )
    kube.save_secret("logto", "test-users", {"users.json": json.dumps(users)})


def sign_in_page_and_webhook(kube: Kube, logto: Logto) -> None:
    """The webhook is made last, so it marks a finished setup: later the sign-in page is the product's own."""
    hook = logto.find("/hooks", "name", "product-api")
    if hook is None:
        method = {
            "identifier": "username",
            "password": True,
            "verificationCode": False,
            "isPasswordPrimary": True,
        }
        page = {
            "signInMode": "SignIn",
            "signUp": {"identifiers": ["username"], "password": True, "verify": False},
            "signIn": {"methods": [method]},
        }
        logto.call("PATCH", "/sign-in-exp", page)
        events = [
            "Organization.Created",
            "Organization.Data.Updated",
            "Organization.Deleted",
            "Organization.Membership.Updated",
        ]
        hook = logto.call(
            "POST", "/hooks", {"name": "product-api", "events": events, "config": {"url": WEBHOOK_URL}}
        )
    values = {"WEBHOOK_LOGTO_SECRET": hook["signingKey"]}
    kube.save_secret("api", "api-webhook-logto", values, reader=READERS["api", "api-webhook-logto"])


def identity(kube: Kube) -> None:
    with Forward(kube, "logto", "app-logto-logto", 3001) as forward:
        logto = Logto(forward)
        management_access(kube, logto)
        logto.ensure("/resources", "indicator", {"name": "api", "indicator": API_RESOURCE})
        # pavedline-begin: web
        if (ROOT / "apps/web").is_dir():
            web_app(kube, logto)
        # pavedline-end
        test_users(kube, logto)
        sign_in_page_and_webhook(kube, logto)
    names = ", ".join(u for u, _ in TEST_USERS)
    print(f"ok: {kube.context}: sign-in is ready; test users {names} (passwords: Secret logto/test-users)")


def tenants(kube: Kube) -> None:
    users = json.loads(kube.secret("logto", "test-users").get("users.json", "[]"))
    if not users:
        fail("there are no test users yet: run `identity` first")
    lines: list[str] = []
    for u in users:
        name, external_id = str(u["company"]), str(u["organization_id"])
        if name not in {c for _, c in TEST_USERS} or not SAFE.fullmatch(external_id):
            fail("Secret logto/test-users holds a company this script did not make")
        lines.append(
            f"insert into tenants (external_id, name) values ('{external_id}', '{name}')"
            " on conflict (external_id) do nothing;"
        )
    r = kube.sql("app", "app_owner", "db-owner", "\n".join(lines) + "\n")
    if r.returncode != 0:
        fail(f"could not add the test companies to the product's database: {r.stderr.strip()}")
    print(f"ok: {kube.context}: the test companies are in the product's database")


def restart(kube: Kube) -> None:
    for (namespace, secret), deployment in READERS.items():
        r = kube.run("-n", namespace, "get", "secret", secret, "--ignore-not-found", "-o", "json")
        if r.returncode != 0:
            fail(f"could not read Secret {namespace}/{secret}: {r.stderr.strip()}")
        meta: dict[str, Any] = json.loads(r.stdout)["metadata"] if r.stdout.strip() else {}
        if RESTART not in (meta.get("annotations") or {}):
            continue
        name = f"deployment/{deployment}"
        unmark = ("annotate", "secret", secret, f"{RESTART}-")
        roll = (("rollout", "restart", name), ("rollout", "status", "--timeout=180s", name))
        running = kube.runs(namespace, deployment)  # a removed app reads the new values when it comes back
        for args in (*roll, unmark) if running else (unmark,):
            r = kube.run("-n", namespace, *args)
            if r.returncode != 0:
                fail(f"could not restart {name} in {namespace}: {r.stderr.strip()}")
        if running:
            print(f"ok: {kube.context}: {name} restarted, it has the new sign-in values")


def main() -> int:
    commands = {"identity": identity, "tenants": tenants, "restart": restart}
    args = sys.argv[1:]
    if (
        len(args) != 2
        or args[1] not in commands
        or not re.fullmatch(r"[a-z0-9]([-a-z0-9]{0,40}[a-z0-9])?", args[0])
    ):
        print("usage: scripts/local_signin.py <project> identity|tenants|restart", file=sys.stderr)
        return 2
    commands[args[1]](Kube(args[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
