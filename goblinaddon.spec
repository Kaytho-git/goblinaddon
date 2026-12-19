# PyInstaller-receptet för GoblinAddon: ett färdigt program för Linux, Windows och Mac (samma recept på alla tre).
# Bygg: pyinstaller goblinaddon.spec   (pip install -r requirements.txt pyinstaller pillow)
# Ut:   dist/GoblinAddon/              (Linux, Windows: mappen med programmet GoblinAddon / GoblinAddon.exe)
#       dist/GoblinAddon.app           (Mac)
# Byggs på varje system för sig (PyInstaller kan inte bygga för ett annat system) – .github/workflows/build.yml.
# Filerna läggs på samma platser som i källkoden, så sökvägarna (__file__) i koden stämmer i båda.
import os
import sys

NAME = "GoblinAddon"
ICON_PNG = "icons/goblinaddon.png"   # PyInstaller gör .ico (Windows) / .icns (Mac) av den (Pillow)

datas = [
    ("qml", "qml"),                          # fönstret (QML, qml/Goblin)
    ("editor", "editor"),                    # editorn (Monaco i WebEngine)
    ("vendor/luacheck", "vendor/luacheck"),  # luacheck som följer med (gcpanel/luacheck_run.py)
    ("gcpanel/lang", "gcpanel/lang"),        # språken
    ("gcpanel/accents.json", "gcpanel"),     # accentfärgerna
    ("icons", "icons"),
    ("fonts", "fonts"),                      # typsnitten (goblinaddon.py, editor/index.html) + licenserna (OFL)
]
if os.path.isfile("gcpanel/version.txt"):     # skrivs av bygget på GitHub (build.yml) – versionen update.py jämför
    datas.append(("gcpanel/version.txt", "gcpanel"))

a = Analysis(
    ["goblinaddon.py"],
    datas=datas,
    hiddenimports=["lupa.lua54"],            # luacheck_run (Lua 5.4)
    excludes=["tkinter", "gi", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSensors", "PySide6.QtSerialPort"],
)

# ── Mindre program: PySide6 tar med alla Qt:s QML-moduler, men fönstret använder bara QtQuick (+ Dialogs, Shapes,
# Window) och QtWebEngine (editorn). Det som aldrig laddas tas bort. Språken: bara engelska och svenska
# (gcpanel/lang). Provat: guiden, översikten och editorn med luacheck i det byggda programmet.
UNUSED_QML = ("Qt3D", "QtCharts", "QtDataVisualization", "QtGraphs", "QtLocation", "QtMultimedia", "QtQuick3D",
              "QtRemoteObjects", "QtScxml", "QtSensors", "QtTest", "QtTextToSpeech", "QtWebView", "QtWayland")
UNUSED_LIBS = ("Qt63D", "Qt6Charts", "Qt6DataVisualization", "Qt6Graphs", "Qt6Location", "Qt6Multimedia",
               "Qt6Quick3D", "Qt6RemoteObjects", "Qt6Scxml", "Qt6Sensors", "Qt6Test", "Qt6TextToSpeech",
               "Qt6WebView", "Qt6SpatialAudio", "Qt6Pdf", "Qt6QuickTest", "Qt6WaylandCompositor")
LANGS = ("en", "sv")


def _keep(dest):
    p = dest.replace("\\", "/")
    parts = p.split("/")
    if "qml" in parts:
        i = parts.index("qml")
        if i + 1 < len(parts) and parts[i + 1].startswith(UNUSED_QML):
            return False
    name = parts[-1]
    if any(f"{lib}." in name or f"{lib}_" in name or name.startswith(lib) or f"lib{lib}" in name
           for lib in UNUSED_LIBS):
        return False
    # Mac: QtCharts.framework/… i stället för libQt6Charts.so
    if any(part.endswith(".framework") and part.startswith(lib.replace("Qt6", "Qt", 1))
           for part in parts for lib in UNUSED_LIBS):
        return False
    if "translations" in parts and name.endswith((".qm", ".pak")):
        lang = name.rsplit(".", 1)[0].split("_", 1)[-1] if name.endswith(".qm") else name[:-4]
        return lang.split("-")[0] in LANGS
    return True


a.datas = [e for e in a.datas if _keep(e[0])]
a.binaries = [e for e in a.binaries if _keep(e[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=NAME,
    icon=ICON_PNG,
    console=False,          # inget konsolfönster (Windows) – luacheck (--luacheck) skriver ändå till röret
    upx=False,              # UPX gör Qt-biblioteken trasiga och larmar antivirus
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{NAME}.app",
        icon=ICON_PNG,
        bundle_identifier="io.github.kaytho-git.goblinaddon",
        info_plist={
            "CFBundleName": NAME,
            "CFBundleDisplayName": NAME,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
        },
    )
