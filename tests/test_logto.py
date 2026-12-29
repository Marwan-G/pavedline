"""Logto as the default sign-in: its chart, its database on the shared server, the stack copier's --auth choice, the
local Secrets and the local address inside the cluster. The API's own tests cover tokens and webhooks."""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins/pavedline"
FILES = PLUGIN / "stacks/nextjs-fastapi/files"
APPS = FILES / "infra/k8s/apps"
LC = PLUGIN / "scripts/local-cluster"
HELM = shutil.which("helm")
BASH = shutil.which("bash")


def product(tmp, *extra, surfaces="api,web"):
    d = pathlib.Path(tmp) / "product"
    d.mkdir()
    r = subprocess.run([sys.executable, str(PLUGIN / "scripts/apply_stack.py"), "--target", str(d), "--pack",
                        "nextjs-fastapi", "--surfaces", surfaces, *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return d


class Copier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def names(self, d):
        return [a["name"] for a in json.loads((d / "infra/local-deploy.json").read_text())["apps"]]

    def test_logto_is_the_default_and_deploys_after_the_database(self):
        d = product(self.tmp)
        self.assertTrue((d / "infra/k8s/apps/logto/values.yaml").is_file())
        self.assertEqual(self.names(d), ["postgres", "logto", "api", "web"])
        self.assertIn("enabled: true\n  database: logto", (d / "infra/k8s/apps/postgres/values.yaml").read_text())

    def test_another_provider_leaves_no_trace_of_logto_in_the_charts(self):
        d = product(self.tmp, "--auth", "other")
        self.assertFalse((d / "infra/k8s/apps/logto").exists())
        self.assertEqual(self.names(d), ["postgres", "api", "web"])
        for app in ("postgres", "api", "web"):
            for name in ("values.yaml", "values-local.yaml"):
                t = (d / "infra/k8s/apps" / app / name).read_text().lower()
                self.assertNotIn("logto", t, app)
                self.assertNotIn("pavedline-", t, app)

    def test_a_product_without_an_api_gets_no_logto(self):
        d = product(self.tmp, surfaces="site")
        self.assertFalse((d / "infra/k8s/apps/logto").exists())
        self.assertEqual(self.names(d), ["site"])


@unittest.skipUnless(HELM, "skipped: helm not on PATH")
class Charts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.dirs = {}
        for auth in ("logto", "other"):
            sub = pathlib.Path(cls.tmp) / auth
            sub.mkdir()
            cls.dirs[auth] = product(sub, "--auth", auth)
        for app in ("logto", "api", "web"):
            cls.dep(cls.dirs["logto"] / "infra/k8s/apps" / app)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def dep(chart):
        r = subprocess.run([HELM, "dependency", "update", str(chart)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr

    def docs(self, app, env, auth="logto"):
        chart = self.dirs[auth] / "infra/k8s/apps" / app
        r = subprocess.run([HELM, "template", "app-" + app, str(chart), "-f", str(chart / f"values-{env}.yaml"),
                            "--namespace", app], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return [x for x in re.split(r"(?m)^---\s*$", r.stdout) if x.strip()]

    def kind(self, docs, kind):
        return [d for d in docs if re.search(rf"(?m)^kind: {kind}$", d)]

    def test_the_admin_console_is_never_exposed(self):
        for env in ("local", "staging", "production"):
            docs = self.docs("logto", env)
            for kind in ("Service", "HTTPRoute", "NetworkPolicy"):
                for d in self.kind(docs, kind):
                    self.assertNotIn("3002", d, (env, kind))
            self.assertEqual(len(self.kind(docs, "HTTPRoute")), 1)
            self.assertIn("http://localhost:3002", self.kind(docs, "Deployment")[0])

    def test_image_is_pinned_and_the_tables_are_made_before_the_sync(self):
        docs = self.docs("logto", "production")
        job = self.kind(docs, "Job")[0]
        self.assertIn("argocd.argoproj.io/hook: PreSync", job)
        self.assertIn("db seed --swe && npm run cli -- db alteration deploy latest", job)
        for d in (job, self.kind(docs, "Deployment")[0]):
            self.assertRegex(d, r'image: "ghcr\.io/logto-io/logto@sha256:[0-9a-f]{64}"')
            self.assertRegex(d, r"name: DB_URL\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: logto-db")
            self.assertIn("runAsUser: 10001", d)
            self.assertIn("readOnlyRootFilesystem: true", d)
        self.assertEqual(self.kind(docs, "Secret"), [])

    def test_private_webhook_addresses_are_allowed_only_locally(self):
        self.assertIn("SSRF_ALLOWED_ADDRESSES", self.kind(self.docs("logto", "local"), "Deployment")[0])
        for env in ("staging", "production"):
            d = self.kind(self.docs("logto", env), "Deployment")[0]
            self.assertNotIn("SSRF_ALLOWED_ADDRESSES", d)
            self.assertRegex(d, r'name: ENDPOINT\n\s+value: "https://auth\.')

    def test_logto_has_its_own_database_and_a_role_that_is_no_superuser(self):
        docs = self.docs("postgres", "production")
        db = self.kind(docs, "Database")[0]
        self.assertRegex(db, r"owner: logto_owner")
        self.assertIn("databaseReclaimPolicy: retain", db)
        role = re.search(r"- name: logto_owner\n(?:\s{8}.*\n)+", self.kind(docs, "Cluster")[0]).group(0)
        for want in ("superuser: false", "createdb: false", "createrole: true", "bypassrls: false", "name: db-logto"):
            self.assertIn(want, role)
        other = "\n".join(self.docs("postgres", "production", auth="other"))
        self.assertNotIn("logto", other)

    def test_the_product_database_refuses_other_roles(self):
        t = (FILES / "services/api/db/roles.sql").read_text()
        self.assertIn("REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC", t)
        self.assertIn("GRANT CONNECT ON DATABASE %I TO app_owner, app_runtime, app_admin", t)

    def test_nobody_can_ask_for_the_admin_console_through_the_public_address(self):
        # Logto 1.47 serves its admin side to any request whose host (or X-Forwarded-Host) is ADMIN_ENDPOINT's.
        for env, proto in (("local", "http"), ("staging", "https"), ("production", "https")):
            docs = self.docs("logto", env)
            route = self.kind(docs, "HTTPRoute")[0]
            self.assertRegex(route, r"remove:\n\s+- X-Forwarded-Host\n\s+- Forwarded\n", env)
            self.assertRegex(route, rf'name: X-Forwarded-Proto\n\s+value: "{proto}"', env)
            for policy in self.kind(docs, "NetworkPolicy"):
                ingress = policy.split("egress:")[0].split("ingress:")
                if len(ingress) > 1:
                    self.assertEqual(re.findall(r"metadata\.name: (\S+)", ingress[1]), ["envoy-gateway-system"], env)

    def test_local_shortcuts_exist_only_locally(self):
        for app, mark in (("api", "port: 10080"), ("api", "metadata.name: logto"), ("web", "port: 10080"),
                          ("logto", "metadata.name: fakes"), ("logto", "metadata.name: api")):
            local = self.kind(self.docs(app, "local"), "NetworkPolicy")[0]
            self.assertIn(mark, local, app)
            for env in ("staging", "production"):
                self.assertNotIn(mark, "\n".join(self.kind(self.docs(app, env), "NetworkPolicy")), (app, env))
        self.assertIn("port: 443", self.kind(self.docs("web", "production"), "NetworkPolicy")[0])


class LocalSecrets(unittest.TestCase):
    def run_script(self, *auth, env_text=None):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        d = product(tmp, *auth, surfaces="api")
        if env_text is not None:
            (d / ".env.local").write_text(env_text)
        stub = tmp / "bin"
        stub.mkdir()
        k = stub / "kubectl"
        k.write_text("#!/usr/bin/env bash\ncase \"$*\" in\n  *'config get-contexts'*) echo kind-pavedline-ci ;;\n"
                     "  *'get nodes'*) echo pavedline-ci-control-plane ;;\n"
                     "  *'seaweedfs'*) exit 1 ;;\n"
                     f"  *'create secret generic '*) s=\"$*\"; n=\"${{s#*secret generic }}\"; cat > \"{tmp}/${{n%% *}}.env\" ;;\n"
                     "esac\nexit 0\n")
        k.chmod(0o755)
        r = subprocess.run([BASH, str(d / "scripts/local_secrets.sh"), "ci"], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{stub}{os.pathsep}{os.environ['PATH']}"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r, lambda n: (tmp / f"{n}.env").read_text() if (tmp / f"{n}.env").exists() else None

    def test_with_logto_nothing_has_to_be_filled_in(self):
        r, secret = self.run_script()
        self.assertEqual(secret("api-auth"),
                         "AUTH_ISSUER=http://auth.localtest.me:8080/oidc\nAUTH_AUDIENCE=http://api.localtest.me:8080\n"
                         "AUTH_JWKS_URL=http://auth.localtest.me:8080/oidc/jwks\n"
                         "AUTH_TENANT_CLAIM=organization_id\n")
        pw = re.search(r"password=(\w{48})", secret("db-logto")).group(1)
        self.assertEqual(secret("logto-db"), f"DB_URL=postgresql://logto_owner:{pw}@db-rw.postgres.svc.cluster.local"
                                             ":5432/logto?sslmode=no-verify\n")
        self.assertNotIn(pw, r.stdout + r.stderr)

    def test_a_provider_in_env_local_is_never_mixed_with_logto(self):
        _, secret = self.run_script(env_text="AUTH_ISSUER=https://x.clerk.accounts.dev\n")
        self.assertEqual(secret("api-auth"), "AUTH_ISSUER=https://x.clerk.accounts.dev\n")

    def test_without_logto_no_logto_secret_and_no_address(self):
        _, secret = self.run_script("--auth", "other")
        self.assertIsNone(secret("logto-db"))
        self.assertIsNone(secret("db-logto"))
        self.assertEqual(secret("api-auth"), "")

    def test_the_webhook_key_reaches_the_api(self):
        _, secret = self.run_script(env_text="WEBHOOK_LOGTO_SECRET=k\n")
        self.assertEqual(secret("api-webhooks"), "WEBHOOK_LOGTO_SECRET=k\n")


class SignInSecrets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_local_charts_read_the_signin_secrets(self):
        d = product(self.tmp) / "infra/k8s/apps"
        web, api = ((d / a / "values-local.yaml").read_text() for a in ("web", "api"))
        self.assertRegex(web, r"envFromSecrets:\n\s+- name: web-signin\n\s+optional: true\n")
        for line in ("LOGTO_ENDPOINT: http://auth.localtest.me:8080", "APP_BASE_URL: http://app.localtest.me:8080",
                     "API_AUDIENCE: http://api.localtest.me:8080"):
            self.assertIn(line, web)
        # .env.local (api-webhooks) comes later in the list, so its value wins
        self.assertRegex(api, r"- name: api-webhook-logto\n\s+optional: true\n(\s+#.*\n)*\s+- name: api-webhooks\n")
        for app in ("web", "api"):
            for f in (d / app).glob("values*.yaml"):
                if f.name != "values-local.yaml":
                    self.assertNotRegex(f.read_text(), "web-signin|api-webhook-logto", f)

    def test_the_setup_script_comes_only_with_logto(self):
        self.assertTrue((product(self.tmp) / "scripts/local_signin.py").is_file())
        with tempfile.TemporaryDirectory() as t:
            d = product(t, "--auth", "other")
            self.assertFalse((d / "scripts/local_signin.py").exists())
            self.assertNotIn("signin", (d / "infra/k8s/apps/web/values-local.yaml").read_text())

    def test_the_web_namespace_exists_before_its_secret(self):
        t = (FILES / "scripts/local_secrets.sh").read_text()
        self.assertRegex(t, r"(?m)^[^#\n]*ensure_namespace web gateway-access=shared")


class SignInChoice(unittest.TestCase):
    """The web app's sign-in code comes with Logto and leaves nothing behind when another provider is chosen."""

    OWN = ("lib/signin.ts", "lib/signin.test.ts", "app/session-bar.tsx", "app/auth/sign-in/route.ts",
           "app/auth/callback/route.ts", "app/auth/sign-out/route.ts", "app/auth/failed/page.tsx", "app/auth/auth.test.ts",
           "playwright.signin.config.ts", "e2e/signin.ts", "e2e/signin.cluster.spec.ts",
           "e2e/session.cluster.spec.ts", "e2e/journeys/journey.ts", "playwright.journeys.config.ts",
           "../../scripts/journeys.sh")

    def web(self, *args, surfaces="api,web"):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        d = product(tmp, *args, surfaces=surfaces)
        return d, d / "apps/web"

    def test_logto_brings_it(self):
        d, web = self.web()
        for f in self.OWN:
            self.assertTrue((web / f).is_file(), f)
        self.assertIn("<SessionBar />", (web / "app/page.tsx").read_text())
        self.assertNotIn("pavedline-", (web / "app/page.tsx").read_text())
        self.assertIn("@logto/next", json.loads((web / "package.json").read_text())["dependencies"])
        self.assertIn("@logto/next@", (d / "pnpm-lock.yaml").read_text())

    def test_without_logto_nothing_is_left(self):
        for args, surfaces in ((("--auth", "other"), "api,web"), ((), "web")):
            d, web = self.web(*args, surfaces=surfaces)
            for f in (*self.OWN, "app/auth"):
                self.assertFalse((web / f).exists(), f)
            for f in ("apps/web/app/page.tsx", "apps/web/package.json", "pnpm-lock.yaml"):
                self.assertNotRegex((d / f).read_text(), r"(?i)logto|SessionBar|pavedline-", f)
            self.assertIn("next", json.loads((web / "package.json").read_text())["dependencies"])

    def test_a_session_is_saved_for_each_user_only_on_request(self):
        t = (FILES / "apps/web/e2e/session.cluster.spec.ts").read_text()
        self.assertIn("for (const user of testUsers())", t)
        self.assertLess(t.index("await signIn(page, user)"), t.index("storageState({ path"))
        self.assertIn("test.skip(!dir", t)
        self.assertIn("process.env.E2E_SESSION_DIR", t)
        self.assertNotIn("Sign out", t)   # signing out would end the session that was just saved

    def test_run_md_explains_the_test_users_only_with_logto(self):
        self.assertIn("test_a_member", (self.web()[0] / "RUN.md").read_text())
        self.assertRegex((self.web()[0] / "RUN.md").read_text(), "(?i)with a web app, open http://app")
        self.assertNotRegex((self.web("--auth", "other")[0] / "RUN.md").read_text(), "test_a_member|pavedline-(begin|end)")

    def test_removed_markers_leave_no_double_blank_line(self):
        for args in ((), ("--auth", "other")):
            self.assertNotIn("\n\n\n", (self.web(*args)[1] / "app/page.tsx").read_text(), args)


class LocalAddress(unittest.TestCase):
    def test_up_sh_sends_localtest_names_to_the_gateway_once(self):
        t = (LC / "up.sh").read_text()
        block = t.split("# 7a.")[1].split("# 7b.")[0]
        self.assertIn("grep -q 'localtest'", block)
        code = re.search(r"python3 -c '\n(.*?)' \"\$corefile\"", block, flags=re.S).group(1)
        corefile = ".:53 {\n    errors\n    kubernetes cluster.local {\n    }\n    forward . /etc/resolv.conf\n}\n"
        r = subprocess.run([sys.executable, "-c", code, corefile], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = json.loads(r.stdout)["data"]["Corefile"]
        self.assertIn(r"    rewrite name regex (.*)\.localtest\.me gateway-local.envoy-gateway-system.svc.cluster.local"
                      " answer auto\n    kubernetes ", new)
        self.assertNotEqual(subprocess.run([sys.executable, "-c", code, "odd"], capture_output=True).returncode, 0)
        m = (LC / "manifests/gateway-local.yaml").read_text()
        self.assertIn("port: 8080", m)
        self.assertIn("targetPort: 10080", m)


if __name__ == "__main__":
    unittest.main()
