"""Pictures pasted into the chat (paste.py): a picture on the clipboard is saved and goes to the AI as a path."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtGui = pytest.importorskip("PySide6.QtGui")
QtCore = pytest.importorskip("PySide6.QtCore")

from gcpanel import paste  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


def test_screenshot_is_saved(app, tmp_path, monkeypatch):
    monkeypatch.setattr(paste, "DIR", str(tmp_path / "att"))
    img = QtGui.QImage(20, 10, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("red"))
    app.clipboard().setImage(img)
    paths = paste.from_clipboard()
    assert len(paths) == 1 and paths[0].endswith(".png") and os.path.getsize(paths[0]) > 0
    assert QtGui.QImage(paths[0]).width() == 20
    it = paste.items(paths)[0]
    assert it["url"].startswith("file://") and it["name"].endswith(".png")


def test_text_is_not_a_picture(app, tmp_path, monkeypatch):
    monkeypatch.setattr(paste, "DIR", str(tmp_path / "att"))
    app.clipboard().setText("/home/x/shot.png")
    assert paste.from_clipboard() == []


def test_copied_picture_file(app, tmp_path, monkeypatch):
    monkeypatch.setattr(paste, "DIR", str(tmp_path / "att"))
    src = tmp_path / "Skärmbild 1.png"
    img = QtGui.QImage(4, 4, QtGui.QImage.Format.Format_RGB32)
    img.save(str(src), "PNG")
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(str(src))])
    app.clipboard().setMimeData(mime)
    paths = paste.from_clipboard()
    assert len(paths) == 1 and os.path.dirname(paths[0]) == str(tmp_path / "att")


def test_message_and_cleanup(tmp_path, monkeypatch):
    assert "- /a/b.png" in paste.note(["/a/b.png"]) and paste.note([]) == ""
    assert paste.shown("look", ["/a/b.png"]) == "look\n[b.png]"
    monkeypatch.setattr(paste, "DIR", str(tmp_path))
    old, new = tmp_path / "old.png", tmp_path / "new.png"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    os.utime(old, (1, 1))
    paste.cleanup()
    assert not old.exists() and new.exists()
