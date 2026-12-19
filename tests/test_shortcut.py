"""Menyposten (gcpanel/shortcut.py): skapad av programmet med sökvägarna där det ligger – ingen hårdkodad dator."""
import os

import pytest

from gcpanel import setup, shortcut


@pytest.fixture
def linux(monkeypatch, tmp_path):
    monkeypatch.setattr(setup, "TEST_DIR", None)   # testläget skriver annars ingen menypost
    monkeypatch.setattr(shortcut.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path / "applications" / "goblinaddon.desktop"


def test_source_entry_points_at_this_checkout(linux):
    assert shortcut.ensure() == str(linux)
    text = linux.read_text()
    script = os.path.join(shortcut.HERE, "goblinaddon.py")
    assert f'Exec="{shortcut.sys.executable}" "{script}"' in text
    assert f"Path={shortcut.HERE}\n" in text and f"Icon={shortcut.ICON}\n" in text
    # inga andra sökvägar än den här utcheckningen (som själv kan ligga under /run/media)
    assert "StartupWMClass=goblinaddon" in text and "/run/media" not in text.replace(shortcut.HERE, "")
    assert os.access(linux, os.X_OK)
    assert shortcut.ensure() is None   # redan rätt → skrivs inte igen


def test_frozen_entry_points_at_program(linux, monkeypatch):
    monkeypatch.setattr(shortcut.sys, "frozen", True, raising=False)
    monkeypatch.setattr(shortcut.sys, "executable", "/opt/Goblin Addon/GoblinAddon")
    shortcut.ensure()
    text = linux.read_text()
    assert 'Exec="/opt/Goblin Addon/GoblinAddon"\n' in text and "Path=/opt/Goblin Addon\n" in text


def test_moved_program_fixes_entry_and_replaces_dead_link(linux, tmp_path):
    linux.parent.mkdir(parents=True)
    os.symlink(tmp_path / "gone.desktop", linux)    # gammal länk till repots borttagna .desktop-fil
    assert shortcut.ensure() == str(linux)
    assert not linux.is_symlink() and "Exec=" in linux.read_text()
    linux.write_text(linux.read_text().replace(shortcut.HERE, "/old/place"))
    assert shortcut.ensure() == str(linux) and "/old/place" not in linux.read_text()


def test_quoting():
    assert shortcut._quote('a "b" $c') == '"a \\"b\\" \\$c"'


def test_nothing_in_test_mode_or_on_mac(linux, monkeypatch):
    monkeypatch.setattr(setup, "TEST_DIR", "/t")
    assert shortcut.ensure() is None and not linux.exists()
    monkeypatch.setattr(setup, "TEST_DIR", None)
    monkeypatch.setattr(shortcut.sys, "platform", "darwin")
    assert shortcut.ensure() is None and not linux.exists()


def test_windows_start_menu(monkeypatch, tmp_path):
    monkeypatch.setattr(setup, "TEST_DIR", None)
    monkeypatch.setattr(setup, "STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(shortcut.sys, "platform", "win32")
    monkeypatch.setattr(shortcut.sys, "frozen", True, raising=False)
    monkeypatch.setattr(shortcut.sys, "executable", r"C:\Apps\It's\GoblinAddon.exe")
    monkeypatch.setattr(shortcut, "windows_path", lambda: str(tmp_path / "GoblinAddon.lnk"))
    calls = []

    def fake_run(argv, **kw):
        calls.append(argv)
        (tmp_path / "GoblinAddon.lnk").write_text("lnk")
        return shortcut.subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(shortcut.subprocess, "run", fake_run)
    assert shortcut.ensure() == str(tmp_path / "GoblinAddon.lnk")
    script = calls[0][-1]
    assert calls[0][0] == "powershell" and "CreateShortcut" in script
    assert r"$s.TargetPath = 'C:\Apps\It''s\GoblinAddon.exe'" in script   # ' dubblas i PowerShell
    assert shortcut.ensure() is None and len(calls) == 1                    # redan rätt
