"""Shared helpers for Pavedline hooks. Python stdlib only."""
import json
import os
import re
import shlex
import sys
from typing import NoReturn, Optional

# Own copy of the key/token lines of the repo-root .sanitize-denylist (kept in
# sync by tests/hooks/test_guard_secrets.py). Cloud-ID and private-IP lines are
# not secrets and are deliberately excluded.
SECRET_PATTERNS = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\bghp_[A-Za-z0-9]{36}\b",
    r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    r"\bAKIA[0-9A-Z]{16}\b",
]

# The gates line a pull request body must carry (design section 9.1). Own copy of
# scripts/pr_checks.py GATES (that file is not installed with the plugin);
# tests/hooks/test_warn_hooks.py checks that both stay equal.
GATES_LINE = re.compile(
    r"^Gates: TDD ✓ · review ✓ \(\d+ found, \d+ fixed\) · security ✓ · "
    r"adversarial (✓|n/a) · verification ✓$",
    re.MULTILINE,
)

ENV_ALLOWED_SUFFIXES = (".example", ".sample", ".template")


def read_event() -> Optional[dict]:
    """Parse the hook JSON from stdin; None on empty or invalid input."""
    try:
        raw = sys.stdin.read()
    except Exception:
        return None
    if not raw.strip():
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def block(reason: str) -> NoReturn:
    sys.stderr.write(reason.rstrip() + "\n")
    sys.exit(2)


def allow() -> NoReturn:
    sys.exit(0)


def is_env_file(path: str) -> bool:
    # Case-insensitive: macOS file systems are, so ".ENV" reads the real file.
    name = os.path.basename(str(path).replace("\\", "/").rstrip("/")).lower()
    if name != ".env" and not name.startswith(".env."):
        return False
    return not name.endswith(ENV_ALLOWED_SUFFIXES)


# ---------------------------------------------------------------------------
# Bash command parsing shared by the guards (heuristic, not a full shell parser)
# ---------------------------------------------------------------------------

ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SEPARATORS = {";", "&&", "||", "|", "&", "|&", "\n"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash"}
# Words that run another command: skip them (and their options) to reach it.
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "nohup", "nice", "time",
            "xargs", "watch", "timeout", "stdbuf", "ionice", "setsid"}
WRAPPER_VALUE_OPTS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U"},
    "doas": {"-u", "-C"},
    "env": {"-u", "-C"},
    "nice": {"-n"},
    "xargs": {"-I", "-n", "-P", "-L", "-s", "-d", "-a", "-E"},
    "watch": {"-n", "-d"},
    "timeout": {"-s", "-k"},
    "ionice": {"-c", "-n", "-p"},
}
CONTROL_WORDS = {"{", "}", "!", "if", "then", "else", "elif", "do", "while", "until"}
MAX_DEPTH = 6


def tokens(command):
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return re.split(r"\s+", re.sub(r"([;|&()])", r" \1 ", command))


def _is_sep(t, parens):
    if not t:
        return False
    if parens and set(t) <= set("()"):
        return True
    return t in SEPARATORS or set(t) <= set(";&|")


def split_commands(toks, parens=False):
    cmds, cur = [], []
    for t in toks:
        if not t:
            continue
        if _is_sep(t, parens):
            cmds.append(cur)
            cur = []
        else:
            cur.append(t)
    cmds.append(cur)
    return cmds


def _substitutions(text):
    """Inner text of $(...), <(...), >(...) and `...` in text."""
    out = []
    for m in re.finditer(r"[$<>]\(", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1 if depth == 0 else i])
    out.extend(re.findall(r"`([^`]*)`", text))
    return out


def unwrap(cmd):
    """Return (assignments, verb, args) with wrappers/prefixes stripped.

    verb is the lower-cased basename without a .exe suffix ('' if none).
    """
    assigns, i = [], 0
    while i < len(cmd):
        t = cmd[i]
        if ASSIGN.match(t):
            assigns.append(t)
            i += 1
            continue
        b = os.path.basename(t).lower()
        if t in CONTROL_WORDS:
            i += 1
            continue
        if b in WRAPPERS:
            i += 1
            while i < len(cmd):
                u = cmd[i]
                if ASSIGN.match(u):
                    assigns.append(u)
                    i += 1
                elif u.startswith("-") and u != "-":
                    i += 1 + (u in WRAPPER_VALUE_OPTS.get(b, ()))
                else:
                    break
            if b == "timeout" and i < len(cmd):
                i += 1  # the duration
            continue
        break
    if i >= len(cmd):
        return assigns, "", []
    verb = os.path.basename(cmd[i]).lower()
    if verb.endswith(".exe"):
        verb = verb[:-4]
    return assigns, verb, cmd[i + 1:]


def shell_commands(command, _depth=0):
    """All simple commands in a Bash string, including those nested in
    bash -c / eval strings, $(...) and backticks. Each is a token list."""
    if _depth > MAX_DEPTH:
        return []
    command = command.replace("\\\n", " ").replace("\n", " ; ")
    out = []
    for inner in _substitutions(command):
        out.extend(shell_commands(inner, _depth + 1))
    for cmd in split_commands(tokens(command), parens=True):
        if not cmd:
            continue
        out.append(cmd)
        _, verb, args = unwrap(cmd)
        if verb == "eval" and args:
            out.extend(shell_commands(" ".join(args), _depth + 1))
        elif verb in SHELLS:
            for j, a in enumerate(args):
                if re.match(r"^-[A-Za-z]*c[A-Za-z]*$", a) and j + 1 < len(args):
                    out.extend(shell_commands(args[j + 1], _depth + 1))
                    break
    return out


# ---------------------------------------------------------------------------
# Project-file helpers shared by the STATE / CLAUDE.md / session hooks
# ---------------------------------------------------------------------------

def event_cwd(event) -> str:
    """Project directory: the event's cwd when present, else the process cwd."""
    cwd = event.get("cwd") if isinstance(event, dict) else None
    return cwd if isinstance(cwd, str) and cwd else os.getcwd()


def resolve_path(event, path) -> str:
    p = os.path.expanduser(str(path))
    return p if os.path.isabs(p) else os.path.join(event_cwd(event), p)


def read_text(path, limit=None) -> str:
    """File contents, or '' when missing or unreadable. `limit` caps the characters read (a hook must stay fast)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read() if limit is None else fh.read(limit)
    except OSError:
        return ""


def count_lines(text: str) -> int:
    """Lines as an editor shows them: a trailing newline adds no line."""
    if not text:
        return 0
    return len(text.split("\n")) - (1 if text.endswith("\n") else 0)


def warn(event_name: str, message: str) -> NoReturn:
    """Tell the user (stderr) and Claude (additionalContext), then exit 0: a warning never blocks."""
    sys.stderr.write(message.rstrip() + "\n")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": message}}))
    sys.exit(0)


# ---------------------------------------------------------------------------
# Record files (PreCompact and Stop hooks)
# ---------------------------------------------------------------------------

RECORD_PATHS = ("STATE.md", "WAITING.md", "decisions/", "handoff/", "docs/intent/", "docs/plans/",
                "docs/retros/", "docs/reviews/")


def project_dir(event) -> str:
    """The product directory: CLAUDE_PROJECT_DIR when set, else the event's cwd."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return env if env else event_cwd(event)


def uncommitted_records(base) -> list:
    """Record files with uncommitted changes (git status --porcelain, limited to RECORD_PATHS); [] on any error."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", base, "status", "--porcelain", "-uall", "--", *RECORD_PATHS],
                           capture_output=True, text=True, timeout=5)
    except Exception:
        return []
    if r.returncode != 0:
        return []
    files = []
    for line in r.stdout.splitlines():
        name = line[3:].split(" -> ")[-1].strip().strip('"')
        if name and name not in files:
            files.append(name)
    return files


# ---------------------------------------------------------------------------
# Size limits, project version and "what comes next" (session, state and stop hooks, records.py, upgrade_project.py)
# ---------------------------------------------------------------------------

STATE_LINES = 60
STATE_LINE_CHARS = 400
STATE_CHARS = 4000  # what the session-start hook can show without cutting
STAMP = ".pavedline.json"
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def clean(text, limit) -> str:
    """One line for the terminal: no control characters, clipped."""
    s = CONTROL.sub(" ", str(text)).strip()
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def state_field(text, name) -> str:
    """The value after `NAME:` at the start of a line, or ''."""
    m = re.search(r"^%s:[ \t]*(.*)$" % re.escape(name), text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def longest_line(text) -> int:
    return max((len(x) for x in text.split("\n")), default=0)


def _version(path) -> tuple:
    try:
        v = json.loads(read_text(path, 100000)).get("version")
        m = re.match(r"^(\d{1,6})\.(\d{1,6})\.(\d{1,6})$", v)
        return tuple(int(x) for x in m.groups()) if m else ()
    except (ValueError, AttributeError, TypeError):
        return ()


def plugin_version() -> tuple:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return _version(os.path.join(root, ".claude-plugin", "plugin.json"))


def project_version(base) -> tuple:
    """The Pavedline version the project's files follow; () when it was never stamped (0.2.0 and older)."""
    return _version(os.path.join(base, STAMP))


def needs_upgrade(base) -> bool:
    return project_version(base) < plugin_version()


def session_file(event) -> str:
    """Where this session's starting point is kept (the plugin's own data folder); '' when there is none."""
    data, sid = os.environ.get("CLAUDE_PLUGIN_DATA"), event.get("session_id")
    if not data or not isinstance(sid, str) or not sid:
        return ""
    import hashlib
    key = hashlib.sha256((sid + "\0" + os.path.realpath(project_dir(event))).encode("utf-8", "replace")).hexdigest()
    return os.path.join(data, "sessions", key[:32] + ".txt")


def state_mark(state) -> str:
    """Changes when a piece of work ends (the step, the wave or the next action moved), not on every note."""
    import hashlib
    return hashlib.sha256("\0".join(state_field(state, k) for k in ("STEP", "WAVE", "NEXT")).encode()).hexdigest()


def write_mark(path, mark) -> None:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(mark)
