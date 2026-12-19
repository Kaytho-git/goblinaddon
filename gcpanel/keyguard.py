"""Keys that must not go along: Push and Save version stop if a file that would be committed looks like a
key (the name, e.g. .env or a .pem) or contains one (GitHub, CurseForge, OpenAI, Anthropic, Google
token, private key …). An addon is downloaded by the players – a key in it is never right, and on GitHub it
cannot be removed from the history afterwards. Never shows the key itself, only file and line.
"""
import os
import re

from .i18n import t as tr

MAX_BYTES = 2 * 1024 * 1024

NAMES = re.compile(r"(^|/)(\.env(\..*)?|.*\.(pem|key|p12|pfx|keystore|jks)|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|"
                   r"credentials(\.json)?|secrets?\.(json|ya?ml|txt|lua)|\.netrc|\.npmrc|\.pypirc)$", re.I)

PATTERNS = [
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI key", re.compile(r"\bsk-(proj-)?[A-Za-z0-9_-]{32,}")),
    ("Google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Google OAuth token", re.compile(r"\bya29\.[0-9A-Za-z_-]{30,}")),
    ("AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("API key or password", re.compile(
        r"""(?i)\b(cf_api_key|api[_-]?key|api[_-]?token|access[_-]?token|secret|password|passwd)\b\s*[:=]\s*["'][^"'\s]{16,}["']""")),
]


def _files(workdir, rel):
    """The file, or the files in a new folder (git shows a new folder as one line)."""
    path = os.path.join(workdir, rel)
    if os.path.isdir(path):
        for root, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if d != ".git"]
            for n in names:
                full = os.path.join(root, n)
                yield os.path.relpath(full, workdir).replace(os.sep, "/"), full
    else:
        yield rel.rstrip("/"), path


def scan(workdir, rels):
    """[(file, what)] for files that look like or contain a key. The key itself is never included."""
    found = []
    for rel in rels:
        for name, path in _files(workdir, rel):
            if NAMES.search(name):
                found.append((name, tr("file name")))
                continue
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    continue
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                continue
            if b"\0" in data[:8192]:   # binary file (image, sound)
                continue
            text = data.decode("utf-8", "replace")
            for what, rx in PATTERNS:
                m = rx.search(text)
                if m:
                    found.append((name, tr("{what}, line {n}", what=tr(what), n=text.count(chr(10), 0, m.start()) + 1)))
                    break
    return found
