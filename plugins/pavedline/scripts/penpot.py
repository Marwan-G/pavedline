#!/usr/bin/env python3
"""Run Penpot, the open-source design tool, on this computer for step 7. One Penpot per computer, one file per product.

Usage: penpot.py up [--web-fonts] | down | status [--json]
       penpot.py file NAME | backup | restore NAME --yes      (each with [--product DIR], default: this folder)

`up` starts five containers that answer on 127.0.0.1 only, makes their passwords, one local account and the token the
design agents use, and installs the hidden browser they work in. `down` removes the containers and keeps the designs
(two Docker volumes). Everything private is in ~/.pavedline/penpot (only you can read it), never in the product.
Telemetry is off, and Penpot contacts nothing outside; `--web-fonts` lets it fetch fonts from Google.
Exit: 0 done, 1 failed, 2 wrong call, 3 needs a yes. Standard library only.
"""
import argparse
import http.cookiejar
import io
import json
import os
import pathlib
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

# Checked 2026-12-31. A tag can be moved, so each image is pinned by its digest too.
IMAGES = {
    "postgres": "postgres:15@sha256:5d4ebd8c2a83b1322d09de54bbc5cf9aa452dad0437209204f6410603599b538",
    "valkey": "valkey/valkey:8.1@sha256:77155c89fcd7fd7a2c129f308630ca0807dc152b913897c7b03e5cfc29197dc0",
    "backend": "penpotapp/backend:2.20.2@sha256:f5cf865fdcadc41bc7483cff17ac4a82af25928d0745a5f7f339256e5400d12d",
    "mcp": "penpotapp/mcp:2.20.2@sha256:68b8401aee51d8dc91a6060cc6553fef6fe7bee9425e6b852f60440f51c5bd61",
    "frontend": "penpotapp/frontend:2.20.2@sha256:abd8ecadae9cb2b57c774fb05ab0afed2dc06ee3a0556783bfdab78f4d82b295",
}
MEMORY = {"postgres": "400m", "valkey": "160m", "backend": "1600m", "mcp": "512m", "frontend": "256m"}
PLAYWRIGHT = "1.64.1"
PREFIX, NETWORK, LABEL = "pavedline-penpot-", "pavedline-penpot", "pavedline=penpot"
PORTS = range(19001, 19011)
EMAIL = "designer@pavedline.local"
NEEDED = 2 * 1024 ** 3
MAX_BACKUP = 20 * 1024 ** 2
WAIT = 120


class Stop(Exception):
    """A problem the user reads as one plain sentence."""


def home():
    return pathlib.Path(os.environ.get("PAVEDLINE_PENPOT_HOME") or pathlib.Path.home() / ".pavedline/penpot")


def write_private(name, text):
    """Whole or not at all, and never readable by another user of this computer."""
    path = home() / name
    tmp = path.with_name(path.name + ".new")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)
    os.replace(tmp, path)


def load():
    try:
        return json.loads((home() / "state.json").read_text())
    except FileNotFoundError:
        return {}


def save(state):
    write_private("state.json", json.dumps(state, indent=2) + "\n")


def docker(*args, check=True, **kw):
    try:
        r = subprocess.run(["docker", *args], capture_output=True, text=True, **kw)
    except FileNotFoundError:
        raise Stop("Docker is not installed. Penpot needs it; /pavedline:doctor says how to get it.")
    if check and r.returncode != 0:
        last = (r.stderr or "").strip().splitlines()[-1:] or ["no message"]
        raise Stop("docker %s failed: %s" % (args[0], last[0][:300]))
    return r


def port_is_free(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    with socket.socket() as s:      # a program on all addresses does not stop the bind above on every system
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def containers():
    """{name: is it running}. Stops when a name is taken by a container Pavedline did not make."""
    found = {}
    for part in IMAGES:
        r = docker("container", "inspect", "--format", '{{index .Config.Labels "pavedline"}}|{{.State.Running}}',
                   PREFIX + part, check=False)
        if r.returncode != 0:
            continue
        label, running = r.stdout.strip().split("|")
        if label != "penpot":
            raise Stop("The container %s%s was not made by Pavedline. Rename or remove it yourself, then try again."
                       % (PREFIX, part))
        found[part] = running == "true"
    return found


def check_docker():
    r = docker("info", "--format", "{{.MemTotal}}", check=False)
    if r.returncode != 0:
        raise Stop("Docker is not running. Start it, then try again.")
    return int(r.stdout.strip() or 0)


def used_memory():
    unit = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3}
    out = docker("stats", "--no-stream", "--format", "{{.MemUsage}}", check=False).stdout
    return sum(float(n) * unit[u] for n, u in re.findall(r"(?m)^([\d.]+)(B|KiB|MiB|GiB) /", out))


class Api:
    """Penpot's own API on this computer."""

    def __init__(self, port):
        self.base = "http://localhost:%d/" % port
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def send(self, path, body=None, kind="application/json", accept="application/json"):
        q = urllib.request.Request(self.base + path, body, {"Content-Type": kind, "Accept": accept})
        return self.http.open(q, timeout=120).read()

    def call(self, command, /, **params):
        try:
            answer = self.send("api/rpc/command/" + command, json.dumps(params).encode())
        except urllib.error.HTTPError as e:
            raise Stop("Penpot refused %s (%d)." % (command, e.code))      # its text can repeat what was sent
        return json.loads(answer) if answer else None

    def ready(self):
        try:
            self.send("readyz")
            return True
        except (OSError, urllib.error.URLError):
            return False

    def login(self, email, password):
        try:
            return self.call("login-with-password", email=email, password=password)
        except Stop:
            return None

    def export(self, file_id):
        body = json.dumps({"file-id": file_id, "type": "detach-libraries"}).encode()
        events = self.send("api/rpc/command/export-binfile", body, accept="text/event-stream").decode()
        found = re.search(re.escape(self.base) + r"(assets/by-id/[0-9a-f-]{36})", events)
        if not found:
            raise Stop("Penpot did not make the backup.")
        return self.send(found.group(1))

    def restore(self, project, name, data):
        line = uuid.uuid4().hex
        body = b"".join(b'--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (line.encode(), k, v.encode())
                        for k, v in ((b"name", name), (b"project-id", project)))
        body += (b'--%s\r\nContent-Disposition: form-data; name="file"; filename="design.penpot"\r\n'
                 b"Content-Type: application/zip\r\n\r\n" % line.encode()) + data + b"\r\n--%s--\r\n" % line.encode()
        events = self.send("api/rpc/command/import-binfile", body, "multipart/form-data; boundary=" + line,
                           "text/event-stream").decode()
        found = re.search(r'file-ids":\["~u([0-9a-f-]{36})"', events)
        if not found:
            raise Stop("Penpot could not read the backup.")
        return found.group(1)


def write_settings(state, web_fonts):
    keys = state.setdefault("keys", {"secret": secrets.token_urlsafe(64), "database": secrets.token_urlsafe(32)})
    save(state)
    flags = ("disable-email-verification enable-login-with-password disable-registration enable-prepl-server "
             "disable-secure-session-cookies enable-mcp disable-telemetry disable-admin-console")
    flags += "" if web_fonts else " enable-air-gapped-conf"
    both = {"PENPOT_FLAGS": flags, "PENPOT_PUBLIC_URI": "http://localhost:%d" % state["port"]}
    files = {
        "postgres": {"POSTGRES_DB": "penpot", "POSTGRES_USER": "penpot", "POSTGRES_PASSWORD": keys["database"]},
        "backend": {**both, "PENPOT_SECRET_KEY": keys["secret"], "PENPOT_DATABASE_URI": "postgresql://penpot-postgres/penpot",
                    "PENPOT_DATABASE_USERNAME": "penpot", "PENPOT_DATABASE_PASSWORD": keys["database"],
                    "PENPOT_REDIS_URI": "redis://penpot-valkey/0", "PENPOT_OBJECTS_STORAGE_BACKEND": "fs",
                    "PENPOT_OBJECTS_STORAGE_FS_DIRECTORY": "/opt/data/assets", "PENPOT_TELEMETRY_ENABLED": "false"},
        # Any web page can call a server on this computer; Penpot's own default here is to answer every one of them.
        "mcp": {"PENPOT_MCP_ALLOWED_HOSTS": "localhost,127.0.0.1,penpot-mcp"},
        "frontend": {**both, "PENPOT_ADMIN_CONSOLE_URI": "http://penpot-admin-console:3000",
                     "PENPOT_INTERNAL_URI": "http://penpot-frontend:8080"},
    }
    for part, values in files.items():
        write_private(part + ".env", "".join("%s=%s\n" % kv for kv in values.items()))


def start(part, *options):
    settings = home() / (part + ".env")
    docker("run", "-d", "--name", PREFIX + part, "--label", LABEL, "--network", NETWORK, "--network-alias", "penpot-" + part,
           "--memory", MEMORY[part], *(("--env-file", str(settings)) if settings.exists() else ()), *options, IMAGES[part])


def remove(found):
    for part in found:
        docker("rm", "--force", PREFIX + part)      # without its volumes: the designs stay


def wait(check, what):
    for _ in range(WAIT):
        if check():
            return
        time.sleep(1)
    raise Stop("%s did not start in %d seconds. Try again, or look at: docker logs %sbackend" % (what, WAIT, PREFIX))


def start_all(state, web_fonts):
    total = check_docker()
    remove(containers())
    if total - used_memory() < NEEDED:
        raise Stop("Penpot needs about 2 GB of free memory in Docker. Stop something else, or give Docker more memory.")
    first = [state["port"]] if state.get("port") else []
    state["port"] = next((p for p in first + list(PORTS) if port_is_free(p)), None)
    if state["port"] is None:
        raise Stop("No free port from 19001 to 19010.")
    write_settings(state, web_fonts)
    for part, image in IMAGES.items():
        if docker("image", "inspect", image, check=False).returncode != 0:
            print("Downloading %s ..." % image.split("@")[0], flush=True)
            docker("pull", "--quiet", image)
    if docker("network", "inspect", NETWORK, check=False).returncode != 0:
        docker("network", "create", "--label", LABEL, NETWORK)
    start("postgres", "-v", PREFIX + "db:/var/lib/postgresql/data")
    start("valkey", "--tmpfs", "/data")
    wait(lambda: docker("exec", PREFIX + "postgres", "pg_isready", "-U", "penpot", check=False).returncode == 0, "The database")
    start("backend", "-v", PREFIX + "assets:/opt/data/assets")
    # The web server wants to know these two names even when the parts are not there.
    start("mcp", "--network-alias", "penpot-exporter", "--network-alias", "penpot-admin-console")
    # No log: the page opens its WebSocket with the token in the address, and the web server writes addresses down.
    start("frontend", "-v", PREFIX + "assets:/opt/data/assets", "-p", "127.0.0.1:%d:8080" % state["port"], "--log-driver", "none")


def signed_in(state):
    api = Api(state["port"])
    me = api.login(EMAIL, state["password"])
    if me is None:
        raise Stop("Penpot does not accept its local account.")
    return api, me


def set_up_account(state):
    state.setdefault("password", secrets.token_urlsafe(18))
    save(state)
    api = Api(state["port"])
    me = api.login(EMAIL, state["password"])
    if me is None:
        docker("exec", "-i", PREFIX + "backend", "python3", "manage.py", "create-profile", "-n", "Designer", "-e", EMAIL,
               input=state["password"] + "\n")      # it asks for the password, so no list of programs shows it
        api, me = signed_in(state)
    write_private("login.txt", "%s\n%s\n" % (EMAIL, state["password"]))
    if not state.get("token"):
        api.call("update-profile-props", props={"mcpEnabled": True})
        state["token"] = api.call("create-access-token", name="pavedline", type="mcp")["token"]
        save(state)


def install_browser():
    """The hidden browser of the design agents: an exact version, and no install script of a package runs."""
    where = home() / "browser"
    if (where / ("ready-" + PLAYWRIGHT)).exists():
        return
    where.mkdir(mode=0o700, exist_ok=True)
    print("Downloading the hidden browser ...", flush=True)
    env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(where / "browsers")}
    for args in (["npm", "install", "--prefix", str(where), "--no-save", "--ignore-scripts", "--no-audit", "--no-fund",
                  "playwright-core@" + PLAYWRIGHT],
                 ["node", str(where / "node_modules/playwright-core/cli.js"), "install", "chromium-headless-shell"]):
        try:
            r = subprocess.run(args, capture_output=True, text=True, env=env, cwd=where)
        except FileNotFoundError:
            raise Stop("Node.js is not installed. /pavedline:doctor says how to get it.")
        if r.returncode != 0:
            raise Stop("The hidden browser could not be installed: %s" % (r.stderr.strip().splitlines() or ["no message"])[-1][:300])
    write_private("browser/ready-" + PLAYWRIGHT, "")


def is_up(state):
    found = containers()
    return bool(state.get("port")) and len(found) == len(IMAGES) and all(found.values())


def up(args):
    home().mkdir(mode=0o700, parents=True, exist_ok=True)
    home().chmod(0o700)
    check_docker()
    state = load()
    if not is_up(state):
        start_all(state, args.web_fonts)
    wait(Api(state["port"]).ready, "Penpot")
    set_up_account(state)
    install_browser()
    print("Penpot is running: http://localhost:%d (only on this computer)" % state["port"])
    print("To look at the design yourself, sign in with the two lines of %s" % (home() / "login.txt"))


def down(args):
    check_docker()
    found = containers()
    remove(found)
    print("Penpot is stopped; the designs are kept." if found else "Penpot was not running.")


def status(args):
    state = load()
    check_docker()
    running = is_up(state)
    if args.json:
        print(json.dumps({"running": running, "port": state.get("port"), "files": state.get("files", {})}))
    else:
        print("Penpot is running: http://localhost:%d" % state["port"] if running else "Penpot is not running.")
    return 0 if running else 1


def running_state():
    check_docker()
    state = load()
    if not is_up(state) or not state.get("token"):
        raise Stop("Penpot is not running. Start it with: penpot.py up")
    return state


def new_file(args):
    state = running_state()
    files = state.setdefault("files", {})
    if args.product not in files:
        api, me = signed_in(state)
        made = api.call("create-file", name=args.name, projectId=me["defaultProjectId"])
        files[args.product] = {"file": made["id"], "team": me["defaultTeamId"], "name": args.name}
        save(state)
    print("The design file of this product: %s" % files[args.product]["name"])


def backup_path(product):
    path = pathlib.Path(product) / "docs/design/design.penpot"
    if path.is_symlink() or product not in map(str, path.parent.resolve().parents):
        raise Stop("docs/design is a link that leaves the product.")
    return path


def backup(args):
    state = running_state()
    entry = state.get("files", {}).get(args.product)
    if not entry:
        raise Stop("This product has no design file yet.")
    path = backup_path(args.product)
    data = signed_in(state)[0].export(entry["file"])
    if len(data) > MAX_BACKUP:
        path = home() / ("backup-%s.penpot" % entry["file"])
        print("The backup is %d MB, too big for Git." % (len(data) // 1024 ** 2))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print("Backup: %s" % path)


def restore(args):
    state = running_state()
    path = backup_path(args.product)
    if not args.yes:
        print("This makes a new design file from %s. The file in use now stays in Penpot, but Pavedline then works in the "
              "new one. Only do this with a backup you made. Ask the user, then add --yes." % path)
        return 3
    try:
        data = path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            z.getinfo("manifest.json")
    except (OSError, KeyError, zipfile.BadZipFile):
        raise Stop("%s is not a Penpot backup." % path)
    api, me = signed_in(state)
    made = api.restore(me["defaultProjectId"], args.name, data)
    state.setdefault("files", {})[args.product] = {"file": made, "team": me["defaultTeamId"], "name": args.name}
    save(state)
    print("Restored: %s" % args.name)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    for name, run in (("up", up), ("down", down), ("status", status), ("file", new_file), ("backup", backup), ("restore", restore)):
        c = sub.add_parser(name)
        c.set_defaults(run=run)
        if name in ("file", "restore"):
            c.add_argument("name")
        if name in ("file", "backup", "restore"):
            c.add_argument("--product", default=".", type=lambda d: str(pathlib.Path(d).resolve()))
        if name == "up":
            c.add_argument("--web-fonts", action="store_true")
        if name == "status":
            c.add_argument("--json", action="store_true")
        if name == "restore":
            c.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)
    if "product" in args:
        args.product = str(pathlib.Path(args.product).resolve())
    try:
        return args.run(args) or 0
    except Stop as e:
        print("penpot: %s" % e, file=sys.stderr)
        return 1
    except urllib.error.URLError:
        print("penpot: Penpot did not answer.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
