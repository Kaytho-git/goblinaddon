"""The game's build (.build.info) and the toc files' Interface/Version."""
import os
import re

INTERFACE_RE = re.compile(r"^(## Interface:[ \t]*)([^\r\n]*)", re.M)
VERSION_RE = re.compile(r"^(## Version:[ \t]*)([^\r\n]*)", re.M)
MAX_RETAIL = 3  # this many retail numbers may remain in the Interface line


def read_build(wow_root, product="wow"):
    """('12.1.7.71423', 120107) from .build.info, or (None, None)."""
    path = os.path.join(wow_root, ".build.info")
    try:
        with open(path, encoding="utf-8") as f:
            lines = [l.rstrip("\r\n") for l in f if l.strip()]
    except OSError:
        return None, None
    cols = [c.split("!")[0] for c in lines[0].split("|")]
    for line in lines[1:]:
        row = dict(zip(cols, line.split("|")))
        if row.get("Product") == product and row.get("Version"):
            v = row["Version"]
            return v, interface_of(v)
    return None, None


def interface_of(version):
    major, minor, patch = (int(x) for x in version.split(".")[:3])
    return major * 10000 + minor * 100 + patch


def is_retail(n):
    return n >= 100000


def parse_interfaces(text):
    m = INTERFACE_RE.search(text)
    if not m:
        return []
    return [int(x) for x in re.findall(r"\d+", m.group(2))]


def parse_version(text):
    m = VERSION_RE.search(text)
    return m.group(2).strip() if m else None


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def bump_interface(text, new):
    """New text with `new` last in the Interface line (oldest retail removed if more than
    MAX_RETAIL), or None if the number is already there. Other games (Forever) are not touched."""
    m = INTERFACE_RE.search(text)
    if not m:
        return None
    nums = [int(x) for x in re.findall(r"\d+", m.group(2))]
    if new in nums:
        return None
    last_retail = max((i for i, n in enumerate(nums) if is_retail(n)), default=len(nums) - 1)
    nums.insert(last_retail + 1, new)
    retail = [n for n in nums if is_retail(n)]
    while len(retail) > MAX_RETAIL:
        oldest = min(retail)
        nums.remove(oldest)
        retail.remove(oldest)
    line = ", ".join(str(n) for n in nums)
    return text[:m.start(2)] + line + text[m.end(2):]


def set_version(text, version):
    m = VERSION_RE.search(text)
    if not m:
        return text
    return text[:m.start(2)] + version + text[m.end(2):]
