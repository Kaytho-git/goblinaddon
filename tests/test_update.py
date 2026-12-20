"""Update of GoblinAddon itself (gcpanel/update.py). Source: a real git clone against its own "GitHub"
(a bare repo in tmp). Prebuilt: the GitHub releases faked."""
import io
import json
import os
import subprocess
import urllib.error

import pytest

from conftest import git, write
from gcpanel import release, update


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """(origin, here, other): here = the program's clone (update.HERE), other = where "I" push new things."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    here = tmp_path / "here"
    git(tmp_path, "clone", "-q", str(origin), str(here))
    write(here / "goblinaddon.py", "print('v1')\n")
    write(here / "requirements.txt", "PySide6\n")
    git(here, "add", "-A")
    git(here, "commit", "-q", "-m", "Första versionen")
    git(here, "push", "-q", "-u", "origin", "main")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    monkeypatch.setattr(update, "HERE", str(here))
    monkeypatch.setattr(update, "VERSION_FILE", str(here / "gcpanel" / "version.txt"))
    return origin, here, other


def _push_new(other, name, title, body=""):
    write(other / name, "x\n")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", title + ("\n\n" + body if body else ""))
    git(other, "push", "-q")


def test_up_to_date(repos):
    info = update.check()
    assert info["kind"] == "git" and info["available"] is False and info["changes"] == []
    assert info["current"] == git(repos[1], "rev-parse", "--short", "HEAD")


def test_new_commits_are_what_is_new(repos):
    _, here, other = repos
    _push_new(other, "a.txt", "Menyposten skapas av programmet",
              "Linux får en .desktop-fil.\n\nCo-Authored-By: Claude <noreply@anthropic.com>\nClaude-Session: https://x")
    _push_new(other, "b.txt", "Uppdateringsrutan")
    info = update.check()
    assert info["available"] and info["upstream"] == "origin/main" and info["blockers"] == []
    assert [c["title"] for c in info["changes"]] == ["Uppdateringsrutan", "Menyposten skapas av programmet"]
    assert info["changes"][1]["body"] == "Linux får en .desktop-fil."   # without Co-Authored-By/Claude-Session
    assert not os.path.exists(here / "a.txt")                           # the check changes no files


def test_update_plan_shown_then_pulls(repos):
    _, here, other = repos
    _push_new(other, "a.txt", "Ny sak")
    info = update.check()
    p = update.plan(info)
    assert p.ok
    text = release.describe(p)
    assert "git pull --ff-only" in text and "Ny sak" not in text and "1" in text
    before = git(here, "rev-parse", "HEAD")
    release.execute(p, None)
    assert (here / "a.txt").exists()
    assert not update.requirements_changed(before)
    assert update.check()["available"] is False


def test_requirements_changed_means_pip(repos):
    _, here, other = repos
    write(other / "requirements.txt", "PySide6\nlupa>=2.0\n")
    git(other, "commit", "-qam", "lupa")
    git(other, "push", "-q")
    before = git(here, "rev-parse", "HEAD")
    release.execute(update.plan(update.check()), None)
    assert update.requirements_changed(before)


def test_stops_for_local_changes_and_commits(repos):
    _, here, other = repos
    _push_new(other, "a.txt", "Ny sak")
    write(here / "goblinaddon.py", "print('mitt eget')\n")       # changed but not committed
    p = update.plan(update.check())
    assert not p.ok and any("not committed" in b for b in p.blockers)
    git(here, "commit", "-qam", "egen")                           # committed but not pushed
    p = update.plan(update.check())
    assert not p.ok and any("not on GitHub" in b for b in p.blockers)
    with pytest.raises(RuntimeError):
        release.execute(p, None)


def test_no_upstream(repos, monkeypatch, tmp_path):
    lone = tmp_path / "lone"
    git(tmp_path, "init", "-q", str(lone))
    write(lone / "f", "x")
    git(lone, "add", "-A")
    git(lone, "commit", "-qm", "x")
    monkeypatch.setattr(update, "HERE", str(lone))
    info = update.check()
    assert info["available"] is False and "no branch" in info["error"]


def test_not_a_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(update, "HERE", str(tmp_path))
    assert update.check()["kind"] == "none"


# ── prebuilt: the releases ──
RELEASES = [
    {"tag_name": "app-v1.2.0", "name": "GoblinAddon app-v1.2.0", "body": "- Uppdateringsrutan\n- Menyposten",
     "published_at": "2026-12-20T10:00:00Z", "html_url": "https://github.com/r/releases/tag/app-v1.2.0",
     "assets": [{"name": "GoblinAddon-linux.tar.gz", "browser_download_url": "https://dl/linux"},
                {"name": "GoblinAddon-windows.zip", "browser_download_url": "https://dl/win"},
                {"name": "GoblinAddon-mac.zip", "browser_download_url": "https://dl/mac"}]},
    {"tag_name": "app-v1.10.0", "name": "", "body": "- Mycket nytt", "published_at": "2027-01-05T10:00:00Z",
     "html_url": "https://github.com/r/releases/tag/app-v1.10.0",
     "assets": [{"name": "GoblinAddon-windows.zip", "browser_download_url": "https://dl/win110"}]},
    {"tag_name": "app-v1.1.0", "name": "old", "body": "", "assets": []},
    {"tag_name": "app-v2.0.0", "name": "draft", "body": "", "draft": True, "assets": []},
    {"tag_name": "DadJoke-1.0", "name": "en addons tagg", "body": "", "assets": []},
]


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    vf = tmp_path / "version.txt"
    vf.write_text("app-v1.1.0\n")
    monkeypatch.setattr(update, "VERSION_FILE", str(vf))
    monkeypatch.setattr(update.sys, "frozen", True, raising=False)
    monkeypatch.setattr(update, "_api", lambda path: RELEASES)
    return vf


def test_release_newer_ones_newest_first(frozen, monkeypatch):
    monkeypatch.setattr(update.sys, "platform", "win32")
    info = update.check()
    assert info["kind"] == "release" and info["available"] and info["current"] == "app-v1.1.0"
    assert [c["title"] for c in info["changes"]] == ["app-v1.10.0", "GoblinAddon app-v1.2.0"]   # 1.10 > 1.2
    assert info["latest"] == "app-v1.10.0" and info["url"] == "https://dl/win110"


def test_release_asset_for_this_system(frozen, monkeypatch):
    frozen.write_text("app-v1.2.0")
    monkeypatch.setattr(update, "_api", lambda path: RELEASES[:1] + RELEASES[2:])
    monkeypatch.setattr(update.sys, "platform", "darwin")
    assert update.check()["available"] is False      # the same version
    frozen.write_text("app-v1.1.0")
    assert update.check()["url"] == "https://dl/mac"
    monkeypatch.setattr(update.sys, "platform", "linux")
    assert update.check()["url"] == "https://dl/linux"


def test_release_error_is_shown_not_raised(frozen, monkeypatch):
    def boom(path):
        raise OSError("GitHub does not show the releases")
    monkeypatch.setattr(update, "_api", boom)
    info = update.check()
    assert info["available"] is False and "GitHub" in info["error"]


def test_api_private_repo_uses_gh(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
    seen = {}

    def run(argv, **kw):
        seen["argv"] = argv
        return subprocess.CompletedProcess(argv, 0, json.dumps(RELEASES), "")
    monkeypatch.setattr(update.net, "urlopen", urlopen)
    monkeypatch.setattr(update.proc, "resolve", lambda argv: argv)
    monkeypatch.setattr(update.subprocess, "run", run)
    assert update._api("repos/x/y/releases") == RELEASES
    assert seen["argv"] == ["gh", "api", "repos/x/y/releases"]


def test_release_text_without_install_part(frozen, monkeypatch):
    """The release text = What's new + the installation (build.yml); the box shows only what is new."""
    install = open(os.path.join(os.path.dirname(__file__), "..", ".github", "release-install.md")).read()
    body = "## Nytt\n- Uppdateringsrutan\n- Menyposten\n\n" + install
    monkeypatch.setattr(update, "_api", lambda path: [dict(RELEASES[0], body=body)])
    assert update.INSTALL_MARK in install
    assert update.check()["changes"][0]["body"] == "- Uppdateringsrutan\n- Menyposten"


def test_report_url():
    """Report a problem: the template with version, way of running and system – nothing else in the link."""
    import urllib.parse
    url = update.report_url("1.2.3")
    base, query = url.split("?", 1)
    assert base == f"https://github.com/{update.REPO}/issues/new"
    q = dict(urllib.parse.parse_qsl(query))
    assert set(q) == {"template", "version", "os"}
    assert q["template"] == "bug_report.yml" and q["version"] == "1.2.3 (source code)" and q["os"]
    tpl = open(os.path.join(os.path.dirname(__file__), "..", ".github", "ISSUE_TEMPLATE", "bug_report.yml")).read()
    assert "id: version" in tpl and "id: os" in tpl                         # the fields the link fills in


def test_https_context_has_certificates():
    """The prebuilt program's OpenSSL may find no root certificates – net.py adds the system's bundle and certifi."""
    from gcpanel import net
    assert net.context().cert_store_stats()["x509_ca"] > 0
