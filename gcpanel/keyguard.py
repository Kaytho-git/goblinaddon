"""Nycklar som inte får följa med: Push och Spara version stoppar om en fil som skulle committas ser ut som en
nyckel (namnet, t.ex. .env eller en .pem) eller innehåller en (GitHub-, CurseForge-, OpenAI-, Anthropic-, Google-
token, privat nyckel …). En addon laddas ner av spelarna – en nyckel i den är aldrig rätt, och på GitHub går
den inte att ta bort ur historiken i efterhand. Visar aldrig själva nyckeln, bara fil och rad.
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
    """Filen, eller filerna i en ny mapp (git visar en ny mapp som en rad)."""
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
    """[(fil, vad)] för filer som ser ut som eller innehåller en nyckel. Nyckeln själv tas aldrig med."""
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
            if b"\0" in data[:8192]:   # binärfil (bild, ljud)
                continue
            text = data.decode("utf-8", "replace")
            for what, rx in PATTERNS:
                m = rx.search(text)
                if m:
                    found.append((name, tr("{what}, line {n}", what=tr(what), n=text.count(chr(10), 0, m.start()) + 1)))
                    break
    return found
