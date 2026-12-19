"""Push och Spara version stoppar för filer som ser ut som eller innehåller en nyckel – och visar aldrig nyckeln."""
import os

from gcpanel import keyguard, newaddon, registry, release

FAKE_GH = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


def test_scan(tmp_path):
    (tmp_path / "Core.lua").write_text("local refreshToken = 0\nlocal secret = nil\nprint('hi')\n")
    (tmp_path / "Bad.lua").write_text(f"-- test\nlocal token = '{FAKE_GH}'\n")
    (tmp_path / ".env").write_text("X=1\n")
    (tmp_path / "Conf.lua").write_text('local api_key = "abcdefghijklmnopqrstuvwx"\n')
    (tmp_path / "icon.tga").write_bytes(b"\0\0\x02" + FAKE_GH.encode())
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "deploy.pem").write_text("x")
    found = dict(keyguard.scan(str(tmp_path), ["Core.lua", "Bad.lua", ".env", "Conf.lua", "icon.tga", "new/"]))
    assert set(found) == {"Bad.lua", ".env", "Conf.lua", "new/deploy.pem"}
    assert "line 2" in found["Bad.lua"] and FAKE_GH not in str(found)


def test_push_and_save_stop(workspace):
    p, a = newaddon.plan(registry.load(), "Keys", title="Keys", notes="", slug="keys", interface="110207")
    release.execute(p, a)
    a = registry.load().get("Keys")
    with open(os.path.join(a.workdir, "Keys.lua"), "a") as f:
        f.write(f"local t = '{FAKE_GH}'\n")
    p = release.push_plan(a, "Oops")          # utan GitHub = Spara version
    assert not p.ok and any("Keys.lua" in b for b in p.blockers)
    assert FAKE_GH not in release.describe(p, a)
    with open(os.path.join(a.workdir, "Keys.lua"), "w") as f:
        f.write("print('fine')\n")
    assert release.push_plan(a, "Fine").ok
