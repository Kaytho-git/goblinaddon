#!/usr/bin/env python3
"""GoblinAddon i Qt/QML (GOBLINCAKES v2-utseende). Starta: ./goblinaddon.py

Provbild utan skärm: GOBLINADDON_SHOT=/sökväg.png [GOBLINADDON_SHOT_MS=6000] [GOBLINADDON_PAGE=addon:DadJoke]
[GOBLINADDON_FILE=<fil i addonen> = läsvyn]
QT_QPA_PLATFORM=offscreen ./goblinaddon.py
"""
import os
import sys

if __name__ == "__main__" and sys.argv[1:2] == ["--luacheck"]:   # färdigbyggt program: luacheck som följer med
    from gcpanel import luacheck_run   # (proc.luacheck_argv) – före Qt, så att den startar snabbt
    luacheck_run.run(sys.argv[2:])

from gcpanel import proc  # noqa: E402

proc.fix_frozen_env()   # färdigbyggt: PATH (Mac) och LD_LIBRARY_PATH (Linux) för git/claude/gh – före gcpanel-importerna

from pathlib import Path

from PySide6.QtCore import Q_ARG, QCoreApplication, QMetaObject, Qt, QTimer, QUrl
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWebEngineQuick import QtWebEngineQuick   # läsvyn/editorn (editor/index.html, Monaco)
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication   # QApplication (inte QGuiApplication): notisen i systemfältet
from PySide6.QtQuick import QQuickWindow  # noqa: F401 – gör att fönstret blir en QQuickWindow (grabWindow i provbilden)

from gcpanel import backend as be
from gcpanel import i18n, look

HERE = Path(__file__).resolve().parent
ICON = HERE / "icons" / "goblinaddon.png"
FONTS = HERE / "fonts"   # IBM Plex Sans/Mono + Chakra Petch (OFL) följer med: samma utseende på alla system


def main():
    # WebEngine måste förberedas före QApplication; själva webbprocessen startar först när en fil öppnas
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    QtWebEngineQuick.initialize()
    app = QApplication(sys.argv)   # Windows/Mac: QSystemTrayIcon (build.notify) kräver QApplication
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
    if os.environ.get("GOBLINADDON_LANG"):   # provbild på ett visst språk (sparas inte)
        i18n._set(os.environ["GOBLINADDON_LANG"])
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if not engine.rootObjects():
        return 1
    win = engine.rootObjects()[0]
    backend.win = win
    demo = os.environ.get("GOBLINADDON_DEMO_CHAT")   # provbild: senaste sessionen ur historiken, skriver inget
    if demo:
        from gcpanel import chatlog
        h = chatlog.history(demo)
        backend._chats[demo] = max(h, key=lambda x: len(x["lines"]))["lines"] if h else []
        backend._open.add(demo)
        backend.chatChanged.emit()
    if os.environ.get("GOBLINADDON_DEMO_LIVE"):   # provbild: Claude arbetar + patchkoll pågår (bara i minnet)
        import time
        backend._runs["KeystoneDisplay"] = None
        backend._activity["KeystoneDisplay"] = {"since": time.time() * 1000 - 83000, "last": "Edit KeystoneDisplay.lua"}
        backend._patch_total, backend._queue = 9, list(backend.reg.addons)[:5]
        backend._patch_line = "Patchkoll: KeystoneDisplay (5 kvar efter den)"
        backend._fetched = time.time() * 1000 - 4 * 60000
        # och att två addons behöver något (DadJoke osläppt, IDidWhatWhen ej pushad) – bara i det som visas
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
    if os.environ.get("GOBLINADDON_FILE"):     # provbild: fliken Filer med en fil öppen i läsvyn
        QTimer.singleShot(1500, lambda: QMetaObject.invokeMethod(
            win, "action", Q_ARG("QVariant", "file:" + os.environ["GOBLINADDON_FILE"])))
    if os.environ.get("GOBLINADDON_ACTION"):   # provbild: öppna en popup (visar bara, kör inget)
        QTimer.singleShot(1500, lambda: QMetaObject.invokeMethod(
            win, "action", Q_ARG("QVariant", os.environ["GOBLINADDON_ACTION"])))
    backend.load_icons()
    # Som det gamla fönstret: hämta från GitHub vid start (inte i en provbild)
    backend.refresh(not os.environ.get("GOBLINADDON_SHOT"))
    if not os.environ.get("GOBLINADDON_SHOT"):   # menyposten (Linux/Windows) – skapas eller rättas i bakgrunden
        import threading
        from gcpanel import shortcut
        threading.Thread(target=shortcut.ensure_quietly, daemon=True).start()
        backend.start_update_checks()   # finns en ny version av GoblinAddon på GitHub? (update.py)

    shot = os.environ.get("GOBLINADDON_SHOT")
    if shot:
        def grab():
            win.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(os.environ.get("GOBLINADDON_SHOT_MS", "6000")), grab)
    ret = app.exec()
    del engine   # QML först, sedan backend – annars varnar bindningarna om "backend of null" vid stängning
    return ret


if __name__ == "__main__":
    sys.exit(main())
