"""The notification about a new patch: notify-send on Linux, otherwise Qt's notification (QSystemTrayIcon) via backend."""
import types

from gcpanel import backend, build


def test_notify_send_only_on_linux(monkeypatch):
    monkeypatch.setattr(build.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(build.subprocess, "Popen", lambda *a, **kw: (_ for _ in ()).throw(OSError("test")))
    monkeypatch.setattr(build.sys, "platform", "linux")
    assert build.notify("WoW", "patch") is True
    for platform in ("win32", "darwin"):
        monkeypatch.setattr(build.sys, "platform", platform)
        assert build.notify("WoW", "patch") is False


def test_linux_without_notify_send(monkeypatch):
    monkeypatch.setattr(build.sys, "platform", "linux")
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    assert build.notify("WoW", "patch") is False


def test_backend_falls_back_to_qt(monkeypatch):
    """Without notify-send backend shows the notification with Qt instead – and it counts as shown."""
    shown, saved = [], []
    monkeypatch.setattr(build, "notify", lambda *a, **kw: False)
    monkeypatch.setattr(build, "should_notify", lambda *a: True)
    monkeypatch.setattr(build, "set_notified", saved.append)
    monkeypatch.setattr(backend.apicheck, "affected", lambda res: [])
    fake = types.SimpleNamespace(interface_=110300, _lacking=2, version="11.3.0.1", _current=lambda r: r,
                                 _notifyOpen=types.SimpleNamespace(emit=None),
                                 newBuild=types.SimpleNamespace(emit=lambda text: None),
                                 _tray_notify=lambda title, body: shown.append((title, body)))
    backend.Backend._maybe_notify(fake, {})
    assert shown and "11.3.0" in shown[0][0]
    assert saved == [110300]


def test_tray_without_qapplication_does_nothing():
    """Without QApplication (e.g. in the tests) or without a system tray: no crash, just False."""
    assert backend.Backend._tray_notify(types.SimpleNamespace(), "WoW", "patch") is False


def test_close_notifications_at_quit():
    """A notification still waiting when the window closes is closed, so a click on it cannot start a new window."""
    import subprocess
    import sys
    from gcpanel import build
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    build._open.append(p)
    build.close_notifications()
    assert p.wait(timeout=5) is not None and build._open == []
