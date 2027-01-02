#!/usr/bin/env python3
"""GoblinAddon in Qt/QML (GOBLINCAKES v2 look). Start: ./goblinaddon.py

Test shot without a screen: GOBLINADDON_SHOT=/path.png [GOBLINADDON_SHOT_MS=6000] [GOBLINADDON_PAGE=addon:DadJoke]
[GOBLINADDON_FILE=<file in the addon> = the read view]
QT_QPA_PLATFORM=offscreen ./goblinaddon.py
"""
import os
import sys

if __name__ == "__main__" and sys.argv[1:2] == ["--luacheck"]:   # prebuilt program: the bundled luacheck
    from gcpanel import luacheck_run   # (proc.luacheck_argv) – before Qt, so that it starts quickly
    luacheck_run.run(sys.argv[2:])
if __name__ == "__main__" and sys.argv[1:2] == ["--api"]:   # WoW's API for the AI in the chat (proc.api_argv)
    from gcpanel import apilookup   # before Qt: a short answer, quickly
    apilookup.main(sys.argv[2:])
if __name__ == "__main__" and len(sys.argv) > 1:   # anything else unknown must not open one more window
    from gcpanel import apilookup
    apilookup.stray_args(sys.argv[1:])

from gcpanel import proc  # noqa: E402

proc.fix_frozen_env()   # prebuilt: PATH (Mac) and LD_LIBRARY_PATH (Linux) for git/claude/gh – before the gcpanel imports

from pathlib import Path

from PySide6.QtCore import Q_ARG, QCoreApplication, QMetaObject, Qt, QTimer, QUrl
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWebEngineQuick import QtWebEngineQuick   # the read view/editor (editor/index.html, Monaco)
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication   # QApplication (not QGuiApplication): the notification in the system tray
from PySide6.QtQuick import QQuickWindow  # noqa: F401 – makes the window a QQuickWindow (grabWindow in the test shot)

from gcpanel import backend as be
from gcpanel import i18n, look

HERE = Path(__file__).resolve().parent
ICON = HERE / "icons" / "goblinaddon.png"
FONTS = HERE / "fonts"   # IBM Plex Sans/Mono + Chakra Petch (OFL) are bundled: the same look on every system


def main():
    # WebEngine must be prepared before QApplication; the web process itself starts only when a file is opened
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    QtWebEngineQuick.initialize()
    app = QApplication(sys.argv)   # Windows/Mac: QSystemTrayIcon (build.notify) requires QApplication
    app.setApplicationName("GoblinAddon")
    app.setDesktopFileName("goblinaddon")
    app.setWindowIcon(QIcon(str(ICON)))
    for f in sorted(FONTS.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    translator = i18n.Translator(app)
    app.installTranslator(translator)
    backend = be.Backend()
    engine = QQmlApplicationEngine()
    backend.engine = engine
    engine.warnings.connect(lambda ws: [print("QML:", w.toString(), file=sys.stderr) for w in ws])
    ctx = engine.rootContext()
    ctx.setContextProperty("backend", backend)
    ctx.setContextProperty("appIconUrl", QUrl.fromLocalFile(str(ICON)))
    ctx.setContextProperty("editorUrl", QUrl.fromLocalFile(str(HERE / "editor" / "index.html")))
    backend.look_check = look.install(engine)
    if os.environ.get("GOBLINADDON_LANG"):   # test shot in a given language (not saved)
        i18n._set(os.environ["GOBLINADDON_LANG"])
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if not engine.rootObjects():
        return 1
    win = engine.rootObjects()[0]
    backend.win = win
    demo = os.environ.get("GOBLINADDON_DEMO_CHAT")   # test shot: the latest session from the history, writes nothing
    if demo:
        from gcpanel import chatlog
        h = chatlog.history(demo)
        backend._chats[demo] = max(h, key=lambda x: len(x["lines"]))["lines"] if h else []
        backend._open.add(demo)
        backend.chatChanged.emit()
    if os.environ.get("GOBLINADDON_DEMO_LIVE"):   # test shot: Claude working + patch check running (only in memory)
        import time
        backend._runs["KeystoneDisplay"] = None
        backend._activity["KeystoneDisplay"] = {"since": time.time() * 1000 - 83000, "last": "Edit KeystoneDisplay.lua"}
        backend._patch_total, backend._queue = 9, list(backend.reg.addons)[:5]
        backend._patch_line = "Patchkoll: KeystoneDisplay (5 kvar efter den)"
        backend._fetched = time.time() * 1000 - 4 * 60000
        # and two addons needing something (DadJoke unreleased, IDidWhatWhen not pushed) – only in what is shown
        from gcpanel import backend as bmod
        real = bmod.status_dict
        def fake(addon, st, real=real):
            d = real(addon, st)
            if addon.name == "DadJoke" and d.get("recent"):
                d["sinceTag"] = [[c[0], c[2]] for c in d["recent"][:3]]
            if addon.name == "IDidWhatWhen" and d.get("recent"):
                d["unpushed"] = [[c[0], c[2]] for c in d["recent"][:2]]
            return d
        bmod.status_dict = fake
        for sig in (backend.runningChanged, backend.activityChanged, backend.patchLineChanged, backend.fetchedChanged):
            sig.emit()
    if os.environ.get("GOBLINADDON_PAGE"):
        win.setProperty("page", os.environ["GOBLINADDON_PAGE"])
    if os.environ.get("GOBLINADDON_FILE"):     # test shot: the Files tab with a file open in the read view
        QTimer.singleShot(1500, lambda: QMetaObject.invokeMethod(
            win, "action", Q_ARG("QVariant", "file:" + os.environ["GOBLINADDON_FILE"])))
    if os.environ.get("GOBLINADDON_ACTION"):   # test shot: open a popup (only shows, runs nothing)
        QTimer.singleShot(1500, lambda: QMetaObject.invokeMethod(
            win, "action", Q_ARG("QVariant", os.environ["GOBLINADDON_ACTION"])))
    backend.load_icons()
    # Like the old window: fetch from GitHub at start (not in a test shot)
    backend.refresh(not os.environ.get("GOBLINADDON_SHOT"))
    if not os.environ.get("GOBLINADDON_SHOT"):   # the menu entry (Linux/Windows) – created or corrected in the background
        import threading
        from gcpanel import shortcut
        threading.Thread(target=shortcut.ensure_quietly, daemon=True).start()
        backend.start_update_checks()   # is there a new version of GoblinAddon on GitHub? (update.py)

    shot = os.environ.get("GOBLINADDON_SHOT")
    if shot:
        def grab():
            win.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(os.environ.get("GOBLINADDON_SHOT_MS", "6000")), grab)
    ret = app.exec()
    from gcpanel import build  # noqa: PLC0415
    build.close_notifications()   # a click on one left open could start a second GoblinAddon
    del engine   # QML first, then backend – otherwise the bindings warn about "backend of null" on close
    return ret


if __name__ == "__main__":
    sys.exit(main())
