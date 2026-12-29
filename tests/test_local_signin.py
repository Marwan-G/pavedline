"""scripts/local_signin.py against a fake Logto (real HTTP, keeps state) and a stub kubectl (keeps Secrets, logs all)."""

import base64
import http.server
import json
import os
import pathlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins/pavedline/stacks/nextjs-fastapi/files/scripts/local_signin.py"
API = "http://api.localtest.me:8080"

STUB = r'''#!@PY@ -ISE
import base64, json, pathlib, sys
d = pathlib.Path("@DIR@")
cfg = json.loads((d / "cfg.json").read_text())
a = sys.argv[1:]
data = sys.stdin.read() if ("exec" in a or "apply" in a) else ""
with open(d / "log.jsonl", "a") as f:
    f.write(json.dumps({"args": a, "stdin": data}) + "\n")
line = " ".join(a)
if "get-contexts" in a:
    print(cfg.get("context", "kind-pavedline-ci")); sys.exit(0)
if "get nodes" in line:
    print(cfg.get("node", "node/pavedline-ci-control-plane")); sys.exit(0)
if "port-forward" in a:
    import time
    if cfg.get("no_forward"):
        sys.stderr.write("error: unable to forward port\n"); sys.exit(1)
    first = (d / "log.jsonl").read_text().count('"port-forward"') == 1
    if cfg.get("first_forward_dies") and first:
        print("Forwarding from 127.0.0.1:%d -> 3001" % cfg["first_forward_dies"], flush=True); sys.exit(1)
    if cfg.get("first_forward_hangs") and first:
        print("Forwarding from 127.0.0.1:%d -> 3001" % cfg["first_forward_hangs"], flush=True); time.sleep(60)
    print("Forwarding from 127.0.0.1:%d -> 3001" % json.loads((d / "port.json").read_text()), flush=True)
    time.sleep(60); sys.exit(0)
if "get deployment" in line:
    if cfg.get("deployment_error"):
        sys.stderr.write("Unable to connect to the server\n"); sys.exit(1)
    n = a[a.index("deployment") + 1]
    print("deployment.apps/" + n if n in cfg.get("running", []) else ""); sys.exit(0)
if "rollout" in a:
    sys.exit(1 if "status" in a and cfg.get("rollout_fails") else 0)
if "annotate" in a:
    p = d / ("secret-%s-%s.json" % (a[a.index("-n") + 1], a[a.index("secret") + 1]))
    o = json.loads(p.read_text()); o["metadata"]["annotations"].pop(a[-1].removesuffix("-")); p.write_text(json.dumps(o)); sys.exit(0)
if "get pods" in line:
    print("db-1"); sys.exit(0)
if "get secret" in line:
    if cfg.get("secret_error"):
        sys.stderr.write("Unable to connect to the server\n"); sys.exit(1)
    p = d / ("secret-%s-%s.json" % (a[a.index("-n") + 1], a[a.index("secret") + 1]))
    if not p.exists():
        sys.stderr.write('Error from server (NotFound): secrets not found\n'); sys.exit(1)
    print(p.read_text()); sys.exit(0)
if "apply" in a:
    o = json.loads(data)
    (d / ("secret-%s-%s.json" % (o["metadata"]["namespace"], o["metadata"]["name"]))).write_text(data); sys.exit(0)
if "exec" in a:
    if "insert into" not in data.lower():
        print(cfg.get("role", "admin-role"))
    elif cfg.get("sql_echo"):
        sys.stderr.write("ERROR: bad\nLINE 1: " + data); sys.exit(3)
    sys.exit(0)
sys.exit(9)
'''


class FakeLogto:
    LISTS = ("resources", "applications", "organizations", "organization-roles", "users", "hooks")

    def __init__(self):
        self.db = {k: [{"id": f"x{i}", "name": f"other {i}", "username": f"other{i}"} for i in range(120)]
                   if k in ("organizations", "users") else [] for k in self.LISTS}
        self.members, self.roles, self.secrets, self.writes, self.exp, self.hosts = {}, {}, {}, [], None, set()
        self.passwords, self.fail_on, self.n = {}, None, 0
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, body=None):
                raw = b"" if body is None else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def handle_any(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.hosts.add(self.headers["Host"])
                u = urllib.parse.urlsplit(self.path)
                if u.path == "/oidc/token":
                    ok = self.headers.get("Authorization", "").startswith("Basic ")
                    return self.answer(200 if ok else 401, {"access_token": "tok-secret-value"})
                if self.headers.get("Authorization") != "Bearer tok-secret-value":
                    return self.answer(401, {"code": "auth"})
                body = json.loads(raw) if raw else None
                if self.command != "GET":
                    if fake.fail_on == (self.command, u.path):
                        return self.answer(500, {"code": "boom", "message": raw.decode()})
                    fake.writes.append((self.command, u.path, body))
                return self.answer(*fake.route(self.command, u.path.removeprefix("/api/").split("/"),
                                               urllib.parse.parse_qs(u.query), body))

            do_GET = do_POST = do_PATCH = handle_any

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    @staticmethod
    def page(items, q):
        n, size = int(q.get("page", ["1"])[0]), int(q.get("page_size", ["20"])[0])
        return 200, items[(n - 1) * size: n * size]

    def route(self, method, p, q, body):
        if p == ["sign-in-exp"]:
            self.exp = body
            return 200, body
        if len(p) == 1 and p[0] in self.LISTS:
            if method == "GET":
                return self.page(self.db[p[0]], q)
            self.n += 1
            o = {**body, "id": f"id{self.n}"}
            if p[0] == "hooks":
                o["signingKey"] = f"hook-signing-key-{self.n}"
            if p[0] == "applications":
                self.secrets[o["id"]] = [{"name": "Default secret", "value": f"web-app-secret-{self.n}"}]
            if p[0] == "users":
                self.passwords[o["id"]] = o.pop("password")
            self.db[p[0]].append(o)
            return 201, o
        if p[0] == "applications" and p[2:] == ["secrets"]:
            return 200, self.secrets[p[1]]
        if p[0] == "users" and p[2:] == ["password"]:
            self.passwords[p[1]] = body["password"]
            return 200, {}
        if p[0] == "organizations" and p[2:] == ["users"]:
            m = self.members.setdefault(p[1], [])
            if method == "GET":
                return self.page([{"id": i} for i in m], q)
            m.extend(body["userIds"])
            return 201, None
        if p[0] == "organizations" and p[2] == "users" and p[4:] == ["roles"]:
            r = self.roles.setdefault((p[1], p[3]), [])
            if method == "GET":
                return self.page([{"id": i} for i in r], q)
            r.extend(body["organizationRoleIds"])
            return 201, None
        return 404, {"code": "no route"}

    def named(self, kind, key="name"):
        return {o[key]: o["id"] for o in self.db[kind] if not o["id"].startswith("x")}


class LocalSignin(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.logto = FakeLogto()
        self.addCleanup(self.logto.close)
        (self.tmp / "p/scripts").mkdir(parents=True)
        (self.tmp / "p/apps/web").mkdir(parents=True)
        if SCRIPT.exists():
            shutil.copy(SCRIPT, self.tmp / "p/scripts/local_signin.py")
        k = self.tmp / "bin/kubectl"
        k.parent.mkdir()
        k.write_text(STUB.replace("@PY@", sys.executable).replace("@DIR@", str(self.tmp)))
        k.chmod(k.stat().st_mode | stat.S_IXUSR)
        self.cfg()
        for name in ("db-logto", "db-owner"):
            data = {"password": base64.b64encode(f"pw-of-{name}".encode()).decode()}
            (self.tmp / f"secret-postgres-{name}.json").write_text(json.dumps({"data": data}))

    def restarts(self):
        return [c["args"][-1] for c in self.calls() if "restart" in c["args"]]

    def cfg(self, **kw):
        (self.tmp / "cfg.json").write_text(json.dumps(kw))

    def env(self, wait="1"):
        (self.tmp / "port.json").write_text(str(self.logto.port))
        return dict(os.environ, PATH=f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", PAVEDLINE_SIGNIN_WAIT=wait)

    def run_it(self, command="identity", *args, wait="1"):
        return subprocess.run([sys.executable, str(self.tmp / "p/scripts/local_signin.py"), "ci", command, *args],
                              capture_output=True, text=True, env=self.env(wait))

    def calls(self):
        p = self.tmp / "log.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def secret(self, ns, name):
        p = self.tmp / f"secret-{ns}-{name}.json"
        if not p.exists():
            return None
        return {k: base64.b64decode(v).decode() for k, v in json.loads(p.read_text())["data"].items()}

    def ok(self, *a, **k):
        r = self.run_it(*a, **k)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_refuses_a_context_that_is_not_this_projects_kind_node(self):
        for cfg in ({"context": "prod"}, {"node": "node/ip-10-0-0-1"}, {"node": "node/pavedline-ci-control-plane-2"}):
            self.cfg(**cfg)
            r = self.run_it()
            self.assertEqual(r.returncode, 1, cfg)
            self.assertIn("refusing", r.stderr)
        self.assertFalse(self.logto.hosts)
        self.assertFalse([c for c in self.calls() if "exec" in c["args"] or "apply" in c["args"]])

    def test_usage_errors(self):
        for a in (("nope",), ("identity", "extra")):
            self.assertEqual(self.run_it(*a).returncode, 2)

    def test_creates_everything_once(self):
        self.ok()
        L = self.logto
        self.assertEqual(L.hosts, {"auth.localtest.me:8080"})
        self.assertEqual([r["indicator"] for r in L.db["resources"]], [API])
        (app,) = L.db["applications"]
        self.assertEqual((app["name"], app["type"], app["oidcClientMetadata"]), ("web", "Traditional", {
            "redirectUris": ["http://app.localtest.me:8080/auth/callback"],
            "postLogoutRedirectUris": ["http://app.localtest.me:8080/"]}))
        (hook,) = L.db["hooks"]
        self.assertEqual(hook["config"]["url"], "http://app-api-api.api.svc.cluster.local/webhooks/logto")
        orgs, users = L.named("organizations"), L.named("users", "username")
        self.assertEqual(set(orgs), {"Test company A", "Test company B"})
        self.assertEqual(set(users), {"test_a_member", "test_b_member"})
        self.assertEqual(L.members, {orgs["Test company A"]: [users["test_a_member"]],
                                     orgs["Test company B"]: [users["test_b_member"]]})
        self.assertEqual(set(map(tuple, L.roles.values())), {(L.named("organization-roles")["member"],)})
        saved = json.loads(self.secret("logto", "test-users")["users.json"])
        self.assertEqual([(u["username"], u["company"], u["organization_id"]) for u in saved],
                         [("test_a_member", "Test company A", orgs["Test company A"]),
                          ("test_b_member", "Test company B", orgs["Test company B"])])
        for u in saved:
            self.assertEqual(L.passwords[users[u["username"]]], u["password"])
        web = self.secret("web", "web-signin")
        self.assertEqual(web["LOGTO_APP_ID"], app["id"])
        self.assertEqual(web["LOGTO_APP_SECRET"], L.secrets[app["id"]][0]["value"])
        self.assertGreaterEqual(len(web["LOGTO_COOKIE_SECRET"]), 32)
        self.assertEqual(self.secret("api", "api-webhook-logto"), {"WEBHOOK_LOGTO_SECRET": hook["signingKey"]})

    def test_second_run_changes_nothing(self):
        self.ok()
        before = {p.name: p.read_text() for p in self.tmp.glob("secret-*")}
        self.logto.writes.clear()
        self.ok()
        self.assertEqual(self.logto.writes, [])
        self.assertEqual({p.name: p.read_text() for p in self.tmp.glob("secret-*")}, before)

    def test_finishes_a_setup_that_stopped_at_any_write(self):
        self.ok()
        steps = [(m, p) for m, p, _ in self.logto.writes]
        want = {k: len(v) for k, v in self.logto.db.items()}
        self.assertGreater(len(steps), 8)
        for i in range(len(steps)):
            with self.subTest(step=steps[i]):
                self.logto.close()
                self.logto = FakeLogto()
                for p in self.tmp.glob("secret-*"):
                    if "postgres" not in p.name:
                        p.unlink()
                self.logto.fail_on = steps[i]
                r = self.run_it()
                self.assertEqual(r.returncode, 1)
                self.assertNotIn("Traceback", r.stderr)
                self.logto.fail_on = None
                self.ok()
                self.assertEqual({k: len(v) for k, v in self.logto.db.items()}, want)
                self.assertEqual([len(v) for v in self.logto.members.values()], [1, 1])
                self.assertEqual([len(v) for v in self.logto.roles.values()], [1, 1])
                self.assertIsNotNone(self.logto.exp)

    def test_a_lost_password_is_replaced_by_one_that_works(self):
        self.ok()
        (self.tmp / "secret-logto-test-users.json").unlink()
        self.ok()
        users = self.logto.named("users", "username")
        for u in json.loads(self.secret("logto", "test-users")["users.json"]):
            self.assertEqual(self.logto.passwords[users[u["username"]]], u["password"])

    def test_an_unreadable_secret_stops_and_replaces_nothing(self):
        self.cfg(secret_error=True)
        self.assertEqual(self.run_it().returncode, 1)
        self.assertFalse([c for c in self.calls() if "apply" in c["args"]])
        self.assertEqual(self.logto.writes, [])

    def assert_no_leak(self, *results):
        values = [v for ns, n in (("logto", "signin-setup"), ("web", "web-signin"), ("api", "api-webhook-logto"))
                  for k, v in (self.secret(ns, n) or {}).items() if k not in ("M2M_ID", "LOGTO_APP_ID")]
        values += [u["password"] for u in json.loads((self.secret("logto", "test-users") or {"users.json": "[]"})["users.json"])]
        values += ["tok-secret-value", "pw-of-db-logto", "pw-of-db-owner", *self.logto.passwords.values()]
        text = " ".join(r.stdout + r.stderr for r in results) + json.dumps([c["args"] for c in self.calls()])
        for v in values:
            self.assertNotIn(v, text)

    def test_no_secret_is_printed_or_passed_as_an_argument(self):
        self.assert_no_leak(self.ok(), self.ok(), self.ok("tenants"))

    def test_no_secret_is_printed_when_something_fails(self):
        self.logto.fail_on = ("POST", "/api/users")
        r1 = self.run_it()
        self.cfg(sql_echo=True)
        r2 = self.run_it()
        self.assertEqual((r1.returncode, r2.returncode), (1, 1))
        self.assertNotIn("Traceback", r1.stderr + r2.stderr)
        sent = [b["password"] for _, p, b in self.logto.writes if p == "/api/users"]
        self.assert_no_leak(r1, r2)
        self.assertFalse([p for p in sent if p in r1.stderr])

    def test_sql_never_runs_as_the_superuser(self):
        self.ok()
        self.ok("tenants")
        for c in (c for c in self.calls() if "exec" in c["args"]):
            role, secret = ("app_owner", "db-owner") if "app" in c["args"] else ("logto_owner", "db-logto")
            self.assertEqual(c["args"][c["args"].index("-U") + 1], role)
            self.assertEqual(c["stdin"].splitlines()[0], f"pw-of-{secret}")
            self.assertNotIn("set role", c["stdin"].lower())

    def test_it_talks_only_to_the_pod_of_this_cluster(self):
        self.ok()
        (forward,) = [c["args"] for c in self.calls() if "port-forward" in c["args"]]
        self.assertEqual(forward[:2], ["--context", "kind-pavedline-ci"])
        self.assertIn("deployment/app-logto-logto", forward)
        self.assertNotIn("PAVEDLINE_GATEWAY_PORT", SCRIPT.read_text())
        self.cfg(no_forward=True)
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)

    BOTH = ["deployment/app-api-api", "deployment/app-web-web"]

    def test_a_running_app_restarts_once_when_its_secret_changed(self):
        self.cfg(running=["app-web-web", "app-api-api"])
        self.ok()
        self.assertEqual(self.restarts(), [])  # an unhealthy app must not stop the setup of the users
        self.ok("restart")
        self.assertEqual(sorted(self.restarts()), self.BOTH)
        self.ok()
        self.ok("restart")
        self.assertEqual(len(self.restarts()), 2)

    def test_a_restart_that_failed_is_done_by_the_next_run(self):
        self.cfg(running=["app-web-web", "app-api-api"], rollout_fails=True)
        self.ok()
        self.assertEqual(self.run_it("restart").returncode, 1)
        self.cfg(running=["app-web-web", "app-api-api"])
        self.ok()  # changes no Secret
        before = len(self.restarts())
        self.ok("restart")
        self.assertEqual(sorted(self.restarts()[before:]), self.BOTH)

    def test_an_app_that_was_removed_needs_no_restart(self):
        self.cfg(running=["app-web-web", "app-api-api"])
        self.ok()
        self.cfg(running=[])
        self.ok("restart")
        self.cfg(running=["app-web-web", "app-api-api"])  # deployed again later, with the new Secret
        self.ok("restart")
        self.assertEqual(self.restarts(), [])

    def test_an_app_that_does_not_run_yet_is_not_restarted(self):
        self.ok()
        self.cfg(running=["app-web-web", "app-api-api"])  # it started later, with the Secret
        self.ok("restart")
        self.assertEqual(self.restarts(), [])

    def test_not_knowing_whether_an_app_runs_is_a_failure(self):
        self.cfg(deployment_error=True)
        self.assertEqual(self.run_it().returncode, 1)
        self.assertFalse((self.tmp / "secret-web-web-signin.json").exists())

    def test_a_connection_that_closed_is_opened_again(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            nobody = s.getsockname()[1]
        for how in ("first_forward_dies", "first_forward_hangs"):  # kubectl may stay when the pod is gone
            with self.subTest(how):
                (self.tmp / "log.jsonl").unlink(missing_ok=True)
                self.cfg(**{how: nobody})
                self.ok(wait="10")
                self.assertEqual(len([c for c in self.calls() if "port-forward" in c["args"]]), 2)

    def test_nothing_is_sent_to_the_port_of_a_closed_connection(self):
        self.cfg(first_forward_dies=9)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import local_signin as m\n"
                "with m.Forward(m.Kube('ci'), 'logto', 'app-logto-logto', 3001) as f:\n"
                " first = f.port(); f.process.wait(); print(first, f.port(), f.port())")
        r = subprocess.run([sys.executable, "-c", code, str(SCRIPT.parent)], capture_output=True, text=True, env=self.env())
        self.assertEqual(r.stdout.split(), ["9", str(self.logto.port), str(self.logto.port)], r.stderr)

    def test_messages_are_cleaned_before_they_are_cut_and_empty_values_are_ignored(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import local_signin as m; m.hide(''); m.hide('S' * 40);"
                "m.fail('x' * (m.MAX_MESSAGE - 20) + 'S' * 40)")
        r = subprocess.run([sys.executable, "-c", code, str(SCRIPT.parent)], capture_output=True, text=True)
        self.assertNotIn("S", r.stderr)
        self.assertEqual(r.stderr.count("***"), 1)

    def test_stops_when_logto_changed(self):
        self.cfg(role="")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Logto", r.stderr)
        self.assertIn("1.47.0", r.stderr)
        self.assertEqual(self.logto.writes, [])
        self.assertFalse([c for c in self.calls() if "insert into" in c["stdin"].lower() or "apply" in c["args"]])

    def test_the_version_in_the_message_is_the_charts(self):
        chart = SCRIPT.parent.parent / "infra/k8s/apps/logto/Chart.yaml"
        self.assertIn(re.search(r'LOGTO_VERSION = "(.+)"', SCRIPT.read_text()).group(1), chart.read_text())

    def test_the_management_role_is_found_by_its_permission(self):
        self.ok()
        sql = " ".join(c["stdin"] for c in self.calls() if "exec" in c["args"])
        self.assertIn("s.name = 'all'", sql)
        self.assertIn("https://default.logto.app/api", sql)
        self.assertNotIn("admin-role", SCRIPT.read_text())

    def test_sign_in_page_is_username_and_password_without_sign_up(self):
        self.ok()
        self.assertEqual(self.logto.exp["signInMode"], "SignIn")
        self.assertEqual(self.logto.exp["signIn"]["methods"], [{"identifier": "username", "password": True,
                                                                "verificationCode": False, "isPasswordPrimary": True}])

    def test_a_product_without_a_web_app_gets_no_web_secret(self):
        shutil.rmtree(self.tmp / "p/apps/web")
        self.ok()
        self.assertEqual(self.logto.db["applications"], [])
        self.assertIsNone(self.secret("web", "web-signin"))

    def test_tenants_rows_use_the_organization_ids(self):
        self.assertEqual(self.run_it("tenants").returncode, 1)
        self.ok()
        (self.tmp / "log.jsonl").unlink()
        self.ok("tenants")
        (call,) = [c for c in self.calls() if "exec" in c["args"]]
        self.assertEqual(call["args"][call["args"].index("-d") + 1], "app")
        self.assertIn("app_owner", call["args"])
        self.assertEqual(call["stdin"].lower().count("on conflict (external_id) do nothing"), 2)
        for name, oid in self.logto.named("organizations").items():
            self.assertIn(f"('{oid}', '{name}')", call["stdin"])
