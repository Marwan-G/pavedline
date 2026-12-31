#!/usr/bin/env python3
"""Run Penpot, the open-source design tool, on this computer for step 7. One Penpot per computer, one file per product.

Usage: penpot.py up [--offline | --web-fonts] | down | status [--json] | versions [--newest] | connect
       penpot.py file NAME | backup | restore NAME --yes      (each with [--product DIR], default: this folder)

`up` starts four containers that answer on 127.0.0.1 only, makes their passwords, one local account and an access token,
and installs the connector (penpot-tools-mcp) with its hidden browser. `down` removes the containers and keeps the designs
(two Docker volumes). Everything private is in ~/.pavedline/penpot (only you can read it), never in the product.
Telemetry is off. Penpot fetches web fonts from Google when a design uses one; `--offline` stops that too.
`connect` is what Claude Code runs: the connector, or a server without tools as long as Penpot is not set up.
`versions` shows what is used; every version is exact, and the newest stable one when this Pavedline was released.
Exit: 0 done, 1 failed, 2 wrong call, 3 needs a yes. Standard library only.
"""
import argparse
import contextlib
import hashlib
import http.cookiejar
import io
import json
import os
import pathlib
import re
import queue
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

# Checked 2026-12-31. A tag can be moved, so each image is pinned by its digest too. PostgreSQL and Valkey are the majors
# of Penpot's own set-up file. The connector and its browser library: penpot-connector/package.json and its lockfile.
IMAGES = {
    "postgres": "postgres:15@sha256:5d4ebd8c2a83b1322d09de54bbc5cf9aa452dad0437209204f6410603599b538",
    "valkey": "valkey/valkey:8.1@sha256:77155c89fcd7fd7a2c129f308630ca0807dc152b913897c7b03e5cfc29197dc0",
    "backend": "penpotapp/backend:2.20.2@sha256:f5cf865fdcadc41bc7483cff17ac4a82af25928d0745a5f7f339256e5400d12d",
    "frontend": "penpotapp/frontend:2.20.2@sha256:abd8ecadae9cb2b57c774fb05ab0afed2dc06ee3a0556783bfdab78f4d82b295",
}
MEMORY = {"postgres": "400m", "valkey": "160m", "backend": "1600m", "frontend": "256m"}
CONNECTOR = pathlib.Path(__file__).resolve().parent / "penpot-connector"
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
    replace_file(home() / name, text.encode())


def replace_file(path, data, mode=0o600):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name)      # a new file that only this user can read
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


@contextlib.contextmanager
def alone():
    """One session at a time: two that start Penpot together would each make a password and remove the other's containers."""
    import fcntl
    home().mkdir(mode=0o700, parents=True, exist_ok=True)
    home().chmod(0o700)
    with os.fdopen(os.open(home() / "lock", os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Another session is using Penpot's set-up; waiting for it ...", file=sys.stderr, flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def load():
    path = home() / "state.json"
    try:
        state = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError:
        state = None
    if not isinstance(state, dict):
        raise Stop("%s is damaged. It holds the password of the designs' database, so put back a copy of it if you have one." % path)
    return state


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
    """Penpot's own API on this computer. Always 127.0.0.1, the address Docker owns: `localhost` can also mean ::1, where
    another program could listen and get the password."""

    def __init__(self, port):
        self.base = "http://127.0.0.1:%d/" % port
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


def write_settings(state):
    keys = state.setdefault("keys", {"secret": secrets.token_urlsafe(64), "database": secrets.token_urlsafe(32)})
    save(state)
    flags = ("disable-email-verification enable-login-with-password disable-registration enable-prepl-server "
             "disable-secure-session-cookies enable-access-tokens disable-telemetry disable-admin-console")
    flags += " enable-air-gapped-conf" if state["offline"] else ""
    both = {"PENPOT_FLAGS": flags, "PENPOT_PUBLIC_URI": "http://127.0.0.1:%d" % state["port"]}
    files = {
        "postgres": {"POSTGRES_DB": "penpot", "POSTGRES_USER": "penpot", "POSTGRES_PASSWORD": keys["database"]},
        "backend": {**both, "PENPOT_SECRET_KEY": keys["secret"], "PENPOT_DATABASE_URI": "postgresql://penpot-postgres/penpot",
                    "PENPOT_DATABASE_USERNAME": "penpot", "PENPOT_DATABASE_PASSWORD": keys["database"],
                    "PENPOT_REDIS_URI": "redis://penpot-valkey/0", "PENPOT_OBJECTS_STORAGE_BACKEND": "fs",
                    "PENPOT_OBJECTS_STORAGE_FS_DIRECTORY": "/opt/data/assets", "PENPOT_TELEMETRY_ENABLED": "false"},
        "frontend": {**both, "PENPOT_ADMIN_CONSOLE_URI": "http://penpot-admin-console:3000",
                     "PENPOT_INTERNAL_URI": "http://penpot-frontend:8080"},
    }
    for part, values in files.items():
        write_private(part + ".env", "".join("%s=%s\n" % kv for kv in values.items()))


def start(part, *options):
    settings = home() / (part + ".env")
    docker("run", "-d", "--name", PREFIX + part, "--label", LABEL, "--network", NETWORK, "--network-alias", "penpot-" + part,
           "--memory", MEMORY[part], *(("--env-file", str(settings)) if settings.exists() else ()), *options, IMAGES[part])


def forget_connection():
    """A connector without Penpot must not send the token to whatever listens on the port next."""
    (home() / "connector.json").unlink(missing_ok=True)


def remove(found):
    forget_connection()
    if found:
        docker("stop", *(PREFIX + part for part in found), check=False)      # the database closes its files
    for part in found:
        docker("rm", "--force", PREFIX + part)      # without its volumes: the designs stay


def wait(check, what):
    for _ in range(WAIT):
        if check():
            return
        time.sleep(1)
    raise Stop("%s did not start in %d seconds. Try again, or look at: docker logs %sbackend" % (what, WAIT, PREFIX))


def start_all(state):
    total = check_docker()
    remove(containers())
    if total - used_memory() < NEEDED:
        raise Stop("Penpot needs about 2 GB of free memory in Docker. Stop something else, or give Docker more memory.")
    first = [state["port"]] if state.get("port") else []
    state["port"] = next((p for p in first + list(PORTS) if port_is_free(p)), None)
    if state["port"] is None:
        raise Stop("No free port from 19001 to 19010.")
    volumes = docker("volume", "ls", "--quiet").stdout.split()
    if PREFIX + "db" in volumes and "keys" not in state:
        raise Stop("The designs of an earlier Penpot are here (Docker volume %sdb), but not their password (%s). Put that file "
                   "back, or, if you do not need those designs, remove the volumes %sdb and %sassets yourself."
                   % (PREFIX, home() / "state.json", PREFIX, PREFIX))
    state["renew"] = True
    write_settings(state)
    for part, image in IMAGES.items():
        if docker("image", "inspect", image, check=False).returncode != 0:
            print("Downloading %s ..." % image.split("@")[0], flush=True)
            docker("pull", "--quiet", image)
    if docker("network", "inspect", NETWORK, check=False).returncode != 0:
        docker("network", "create", "--label", LABEL, NETWORK)
    for name in ("db", "assets"):
        docker("volume", "create", "--label", LABEL, "--label", "pavedline.home=%s" % home(), PREFIX + name)
    start("postgres", "-v", PREFIX + "db:/var/lib/postgresql/data")
    start("valkey", "--tmpfs", "/data")
    wait(lambda: docker("exec", PREFIX + "postgres", "pg_isready", "-U", "penpot", check=False).returncode == 0, "The database")
    # The web server wants to know the names of these parts, though none of them is started.
    start("backend", "-v", PREFIX + "assets:/opt/data/assets", "--network-alias", "penpot-mcp", "--network-alias",
          "penpot-exporter", "--network-alias", "penpot-admin-console")
    # No log: it would hold every address the user opens, with the ids of files.
    start("frontend", "-v", PREFIX + "assets:/opt/data/assets", "-p", "127.0.0.1:%d:8080" % state["port"], "--log-driver", "none")
    state["images"] = IMAGES
    save(state)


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
        for old in ("token", "token_id", "old_tokens", "files"):      # a new account, so these belong to a Penpot that is gone
            state.pop(old, None)
        save(state)
    write_private("login.txt", "%s\n%s\n" % (EMAIL, state["password"]))
    if state.get("renew") or not state.get("token"):    # a new one for each start: the old one may have gone to a wrong program
        made = api.call("create-access-token", name="pavedline")
        state["old_tokens"] = state.get("old_tokens", []) + ([state["token_id"]] if state.get("token_id") else [])
        state.update(token=made["token"], token_id=made["id"], renew=False)
        save(state)
    while state.get("old_tokens"):
        api.call("delete-access-token", id=state["old_tokens"][0])
        state["old_tokens"].pop(0)
        save(state)
    connection = {"token": state["token"], "baseUrl": "http://127.0.0.1:%d" % state["port"], "editing": True}
    write_private("connector.json", json.dumps(connection) + "\n")      # the connector reads it again on every call


def versions():
    wanted = json.loads((CONNECTOR / "package.json").read_text())["dependencies"]
    tag = {part: image.split("@")[0].split(":")[1] for part, image in IMAGES.items()}
    return {"Penpot": tag["backend"], "penpot-tools-mcp": wanted["penpot-tools-mcp"], "Playwright": wanted["playwright"],
            "PostgreSQL": tag["postgres"], "Valkey": tag["valkey"]}


def node_version():
    try:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.match(r"v(\d+)\.(\d+)", out)
    return (int(found.group(1)), int(found.group(2))) if found else None


def ready_mark():
    return "connector/ready-" + hashlib.sha256((CONNECTOR / "package-lock.json").read_bytes()).hexdigest()[:16]


def install_connector():
    """Exactly the lockfile, with its checksums, and no install script of a package runs."""
    where = home() / "connector"
    if (home() / ready_mark()).exists():
        return
    where.mkdir(mode=0o700, exist_ok=True)
    for old in where.glob("ready-*"):
        old.unlink()
    print("Downloading the connector and its hidden browser ...", flush=True)
    for f in ("package.json", "package-lock.json"):
        write_private("connector/" + f, (CONNECTOR / f).read_text())
    env = {**allowed_env(), "PLAYWRIGHT_BROWSERS_PATH": str(home() / "browsers")}
    env.update({k: v for k, v in os.environ.items() if k.lower().startswith("npm_config_")
                or k.lower() in ("http_proxy", "https_proxy", "no_proxy", "node_extra_ca_certs", "playwright_download_host")})
    for args in (["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                 ["node", "node_modules/playwright/cli.js", "install", "--only-shell", "chromium"]):
        try:
            r = subprocess.run(args, capture_output=True, text=True, env=env, cwd=where, timeout=600)
        except FileNotFoundError:
            raise Stop("npm is not installed. It comes with Node.js: https://nodejs.org/en/download")
        except subprocess.TimeoutExpired:
            raise Stop("The connector was not downloaded in 10 minutes. Try again.")
        if r.returncode != 0:
            raise Stop("The connector could not be installed: %s" % (r.stderr.strip().splitlines() or ["no message"])[-1][:300])
    write_private(ready_mark(), "")


def is_up(state):
    found = containers()
    return bool(state.get("port")) and state.get("images") == IMAGES and len(found) == len(IMAGES) and all(found.values())


def up(args):
    check_docker()
    if (node_version() or (0, 0)) < (22, 12):
        raise Stop("The connector needs Node.js 22.12 or newer: https://nodejs.org/en/download")
    state = load()
    offline = state.get("offline", False) if args.offline is None else args.offline
    if not is_up(state) or offline != state.get("offline"):
        state["offline"] = offline
        start_all(state)
    wait(Api(state["port"]).ready, "Penpot")
    set_up_account(state)
    install_connector()
    print("Penpot is running: http://127.0.0.1:%d (only on this computer)" % state["port"])
    print("To look at the design yourself, sign in with the two lines of %s" % (home() / "login.txt"))


def down(args):
    forget_connection()         # also when Docker is already stopped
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
        print("Penpot is running: http://127.0.0.1:%d" % state["port"] if running else "Penpot is not running.")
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
    print("The design file of this product: %s\nfileId: %s" % (files[args.product]["name"], files[args.product]["file"]))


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
        print("The backup is %d MB, too big for Git, so it is not in the product." % (len(data) // 1024 ** 2))
        if backup_path(args.product).exists():
            print("docs/design/design.penpot still holds an older design. Remove it, or say so in DESIGN.md.")
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_file(backup_path(args.product) if path.name == "design.penpot" else path, data, 0o644)
    print("Backup: %s" % path)


def restore(args):
    state = running_state()
    path = backup_path(args.product)
    if not args.yes:
        print("This makes a new design file from %s. The file in use now stays in Penpot, but Pavedline then works in the "
              "new one. Only do this with a backup you made. Ask the user, then add --yes." % path)
        return 3
    if path.exists() and path.stat().st_size > MAX_BACKUP:
        raise Stop("%s is larger than %d MB, so Pavedline did not make it." % (path, MAX_BACKUP // 1024 ** 2))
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
    print("Restored: %s\nfileId: %s" % (args.name, made))


def newest_stable(tags):
    return max((v for v in tags if re.fullmatch(r"\d+\.\d+\.\d+", v)), key=lambda v: [int(n) for n in v.split(".")])


def newest(name):
    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pavedline"}), timeout=20) as r:
            return json.load(r)
    if name == "Penpot":
        found = get("https://api.github.com/repos/penpot/penpot/releases?per_page=50")
        return newest_stable(r["tag_name"] for r in found if not r["prerelease"] and not r["draft"])
    return get("https://registry.npmjs.org/-/package/%s/dist-tags" % name.lower())["latest"]


def show_versions(args):
    behind = 0
    for name, version in versions().items():
        line = "%-17s %s" % (name, version)
        if name in ("PostgreSQL", "Valkey"):
            line += "  (the one Penpot's own set-up uses)"
        elif args.newest:
            latest = newest(name)
            behind += latest != version
            line += "  (newest stable: %s)" % latest if latest != version else "  (the newest stable)"
        print(line)
    return 1 if behind else 0


def allowed_env():
    """The connector and its installer are other people's programs: they get what they need, not the user's keys."""
    return {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "LD_LIBRARY_PATH")}


def connector_env():
    return {**allowed_env(), "PENPOT_RANDOM_STATE_FILE": str(home() / "connector.json"), "PENPOT_CACHE_DIR": str(home() / "cache"),
            "PENPOT_JOURNAL_DIR": str(home() / "journal"), "PENPOT_LOCK_DIR": str(home() / "locks"),
            "PENPOT_SEMANTICS_DIR": str(home() / "semantics"),
            "PLAYWRIGHT_BROWSERS_PATH": str(home() / "browsers"), "PENPOT_MCP_BROWSER": "none"}


def connect(args):
    command = ["node", str(home() / "connector/node_modules/penpot-tools-mcp/bin/penpot-tools-mcp.mjs")]
    mark = home() / ready_mark()
    if mark.exists():
        os.execvpe("node", command, connector_env())
    lines, hello = queue.Queue(), None

    def read():
        for line in sys.stdin:
            lines.put(line)
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()

    def say(message):
        print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)
    while not (hello and mark.exists()):        # Penpot is not set up: a polite server without tools
        try:
            line = lines.get(timeout=1)
        except queue.Empty:
            continue
        if line is None:
            return
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if not isinstance(m, dict) or "id" not in m or "method" not in m:
            continue
        if m["method"] == "initialize":
            hello = m
            say({"id": m["id"], "result": {"protocolVersion": (m.get("params") or {}).get("protocolVersion", "2025-06-18"),
                 "capabilities": {"tools": {"listChanged": True}}, "serverInfo": {"name": "penpot", "version": "1"}}})
        elif m["method"] in ("tools/list", "ping"):
            say({"id": m["id"], "result": {"tools": []} if m["method"] == "tools/list" else {}})
        else:
            say({"id": m["id"], "error": {"code": -32601, "message": "Penpot is not set up. Step 7 of Pavedline sets it up."}})
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=connector_env())
    child.stdin.write(json.dumps(hello) + "\n")
    child.stdin.flush()
    child.stdout.readline()                     # its answer to the greeting that was answered above
    child.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    child.stdin.flush()

    def forward():
        for line in child.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
        os._exit(child.wait())                  # the connector ended, so this ends too
    say({"method": "notifications/tools/list_changed"})
    threading.Thread(target=forward, daemon=True).start()
    while (line := lines.get()) is not None:
        child.stdin.write(line)
        child.stdin.flush()
    child.stdin.close()
    try:
        child.wait(10)
    except subprocess.TimeoutExpired:
        child.kill()


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    for name, run in (("up", up), ("down", down), ("status", status), ("file", new_file), ("backup", backup), ("restore", restore),
                      ("versions", show_versions), ("connect", connect)):
        c = sub.add_parser(name)
        c.set_defaults(run=run)
        if name in ("file", "restore"):
            c.add_argument("name")
        if name in ("file", "backup", "restore"):
            c.add_argument("--product", default=".", type=lambda d: str(pathlib.Path(d).resolve()))
        if name == "up":
            fonts = c.add_mutually_exclusive_group()
            fonts.add_argument("--offline", action="store_true", default=None)
            fonts.add_argument("--web-fonts", dest="offline", action="store_false")
        if name == "versions":
            c.add_argument("--newest", action="store_true")
        if name == "status":
            c.add_argument("--json", action="store_true")
        if name == "restore":
            c.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)
    if "product" in args:
        args.product = str(pathlib.Path(args.product).resolve())
    try:
        if args.command in ("up", "down", "file", "backup", "restore"):
            with alone():
                return args.run(args) or 0
        return args.run(args) or 0
    except Stop as e:
        print("penpot: %s" % e, file=sys.stderr)
        return 1
    except urllib.error.URLError:
        print("penpot: %s did not answer." % ("The internet" if args.command == "versions" else "Penpot"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
