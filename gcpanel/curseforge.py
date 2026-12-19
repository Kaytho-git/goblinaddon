"""CurseForge-guiden: släpp till CurseForge för en addon som har ett GitHub-repo men inget släpp ännu, som en
release.Plan (visas före OK, gör sedan exakt det).

Användaren skapar projektet och en API-token på CurseForge (texten i PlanPop säger hur) och klistrar in
projekt-id och token. Planen:
  - skriver `.github/workflows/release.yml` (en tagg = toc:ns ## Version → BigWigs packager laddar upp) och
    `.pkgmeta` (vad som inte följer med zippen: AI-filerna, docs, README …),
  - först token som hemligheten CF_API_KEY i repot (`gh secret set`, token via stdin – syns aldrig i planen,
    i kommandoraden, i loggen eller i en fil) och en kontroll med `gh secret list` att den finns; misslyckas det
    har inget annat ändrats,
  - committar sedan bara de två filerna och pushar,
  - sist registret: release = true, taggen = toc-versionen (som KeystoneDisplay).
Efter det fungerar Släpp-knappen som för de andra addonsen.
"""
import json
import os
import re
import subprocess

from . import gitinfo, newaddon, proc, registry, release, toc
from .i18n import t as tr
from .removeaddon import entry_spans

WORKFLOW = ".github/workflows/release.yml"
PKGMETA = ".pkgmeta"
PROJECT_RE = re.compile(r"^\d{1,10}$")
IGNORE = ["README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "docs", ".luacheckrc", "tests"]


def workflow_text(toc_file, title, project_id):
    return f"""name: Release

# Pushing a tag (named after the .toc's "## Version") uploads that version to CurseForge.
# Plain pushes never upload. Written by GoblinAddon.
on:
  push:
    tags:
      - '*'

jobs:
  release:
    runs-on: ubuntu-latest
    permissions:
      contents: write
    env:
      CF_API_KEY: ${{{{ secrets.CF_API_KEY }}}}
      GITHUB_OAUTH: ${{{{ secrets.GITHUB_TOKEN }}}}
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - name: Check tag matches .toc version
        run: |
          version=$(grep -m1 '^## Version:' '{toc_file}' | sed 's/^## Version:[[:space:]]*//' | tr -d '\\r[:space:]')
          if [ "$version" != "$GITHUB_REF_NAME" ]; then
            echo "Tag $GITHUB_REF_NAME does not match .toc version $version"
            exit 1
          fi

      # Commit messages since the previous tag, without Co-Authored-By lines and version bumps
      - name: Write changelog
        run: |
          prev=$(git describe --tags --abbrev=0 "$GITHUB_REF_NAME^" 2>/dev/null || true)
          range=${{prev:+$prev..}}$GITHUB_REF_NAME
          {{
            echo "# {title}"
            echo
            echo "## $GITHUB_REF_NAME ($(date -u +%F))"
            echo
            git log "$range" --no-merges --pretty=format:'- %s%n%w(0,4,4)%b' -- . ':!.github' ':!.pkgmeta' \\
              | grep -viE '^[[:space:]]*co-authored-by:|^- Bump version to ' \\
              | sed '/^[[:space:]]*$/d'
          }} > .release-changelog.md
          cat .release-changelog.md

      - name: Package and upload
        uses: BigWigsMods/packager@v2
        with:
          args: -p {project_id}
"""


def pkgmeta_text(name):
    lines = [f"package-as: {name}", "",
             "# Written by the release workflow (commit messages without Co-Authored-By lines).",
             "manual-changelog:", "  filename: .release-changelog.md", "  markup-type: markdown", "",
             "# Only for development – not in the zip players download.", "ignore:"]
    lines += [f"  - {x}" for x in IGNORE]
    return "\n".join(lines) + "\n"


def update_entry(text, name, changes):
    """addons.json där posten `name` har fått `changes`; resten av filen orörd."""
    for a, b in entry_spans(text):
        entry = json.loads(text[a:b])
        if entry.get("name") != name:
            continue
        entry.update(changes)
        body = ",\n".join(f"      {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in entry.items())
        new = text[:a] + "{\n" + body + "\n    }" + text[b:]
        json.loads(new)  # måste fortfarande vara giltig JSON
        return new
    raise ValueError(name)


def _toc_title(addon, toc_file):
    try:
        m = re.search(r"^##\s*Title:\s*(.+?)\s*$", toc.read(addon.path(toc_file)), re.M)
    except OSError:
        return addon.name
    title = re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", m.group(1)) if m else addon.name   # färgkoder bort
    return title.replace('"', "").replace("$", "").replace("`", "") or addon.name


def step_secret(repo, token):
    """Python-steg: token som hemligheten CF_API_KEY i repot. Via stdin, aldrig i kommandoraden eller en fil."""
    def run():
        try:
            r = subprocess.run(proc.resolve(["gh", "secret", "set", "CF_API_KEY", "--repo", repo]), input=token,
                               capture_output=True, env=gitinfo.ENV, timeout=60, **proc.kwargs())
        except (subprocess.SubprocessError, RuntimeError) as e:   # timeout, programmet kan inte köras
            raise OSError(str(e)) from e
        if r.returncode != 0:
            raise OSError((r.stderr or r.stdout or "gh secret set").strip().replace(token, "***"))
        # finns den verkligen? (gh secret list visar bara namnen, aldrig värdena)
        try:
            r = subprocess.run(proc.resolve(["gh", "secret", "list", "--repo", repo]), capture_output=True,
                               env=gitinfo.ENV, timeout=60, **proc.kwargs())
        except (subprocess.SubprocessError, RuntimeError) as e:
            raise OSError(str(e)) from e
        if r.returncode != 0 or not any(ln.split()[:1] == ["CF_API_KEY"] for ln in r.stdout.splitlines()):
            raise OSError(tr("GitHub does not list the secret CF_API_KEY afterwards – nothing else was changed."))
    return run


def step_registry(name, changes, expected):
    """Python-steg sist: registret får release = true – bara om det inte ändrats sedan planen räknades ut."""
    def run():
        with open(registry.REGISTRY, encoding="utf-8") as f:
            now = f.read()
        if now != expected:
            raise OSError(tr("addons.json has changed since the preview – redo it."))
        toc.write(registry.REGISTRY, update_entry(now, name, changes))
    return run


def plan(addon, project_id, token):
    """Plan. Inget ändras här, och token syns inte i planen."""
    project_id, token = (project_id or "").strip(), (token or "").strip()
    p = release.Plan(tr("Release {name} to CurseForge – set up", name=addon.name))
    p.reload = True
    if addon.release:
        p.blockers.append(tr("{name} can already be released to CurseForge.", name=addon.name))
        return p
    if not addon.repo:
        p.blockers.append(tr("CurseForge uploads run on GitHub: connect GitHub first (Settings), then push the addon."))
        return p
    if not PROJECT_RE.match(project_id):
        p.blockers.append(tr("The project ID is a number – it is on the project's page on CurseForge."))
    if len(token) < 20 or any(c.isspace() for c in token):
        p.blockers.append(tr("Paste the API token from CurseForge (a long code without spaces)."))
    toc_file = addon.toc[0] if addon.toc else None
    version = None
    if toc_file:
        try:
            m = re.search(r"^##\s*Version:\s*(\S+)", toc.read(addon.path(toc_file)), re.M)
            version = m.group(1) if m else None
        except OSError:
            pass
    if not version or version.startswith("@"):
        p.blockers.append(tr("The toc needs a ## Version line (e.g. 1.0.0) – the tag is made from it."))
    for rel in (WORKFLOW, PKGMETA):
        if os.path.exists(addon.path(rel)):
            p.blockers.append(tr("{file} already exists – this guide does not overwrite it.", file=rel))
    if p.blockers:
        return p
    title = _toc_title(addon, toc_file)
    p.files = {WORKFLOW: ("", workflow_text(toc_file, title, project_id)), PKGMETA: ("", pkgmeta_text(addon.name))}
    g = lambda *a: release._git(addon, *a)  # noqa: E731
    with open(registry.REGISTRY, encoding="utf-8") as f:
        reg_text = f.read()
    changes = {"release": True, "tag_prefix": "", "version_in_toc": True}
    p.notes += [
        tr("CurseForge project: {id}. The token is stored as the secret CF_API_KEY in {repo} – it is not shown here and is not saved anywhere else.", id=project_id, repo=addon.repo),  # noqa: E501
        tr("After this, Release makes a tag from the toc version ({version} now) and GitHub uploads it to CurseForge.", version=version),  # noqa: E501
        tr("Only the two new files are committed – other changes stay as they are."),
    ]
    # token först: misslyckas den har inget annat ändrats och guiden kan köras igen
    p.first.append((tr("Store the token as the secret CF_API_KEY in {repo}", repo=addon.repo), step_secret(addon.repo, token)))
    p.commands += [
        (tr("Add the two files"), g("add", "--", WORKFLOW, PKGMETA)),
        ("Commit: Release to CurseForge on tags", g("commit", "-m", "Release to CurseForge on tags", "--", WORKFLOW, PKGMETA)),
        (tr("Push {branch}", branch=addon.branch), g("push", "origin", addon.branch)),
        (tr("addons.json: {name} can be released (tag = toc version)", name=addon.name),
         step_registry(addon.name, changes, reg_text)),
    ]
    return p
