# The PyInstaller recipe for GoblinAddon: a finished program for Linux, Windows and Mac (the same recipe on all three).
# Build: pyinstaller goblinaddon.spec   (pip install -r requirements.txt pyinstaller pillow)
# Out:  dist/GoblinAddon/              (Linux, Windows: the folder with the program GoblinAddon / GoblinAddon.exe)
#       dist/GoblinAddon.app           (Mac)
# Built on each system separately (PyInstaller cannot build for another system) – .github/workflows/build.yml.
# The files are put in the same places as in the source, so the paths (__file__) in the code are right in both.
import os
import sys

NAME = "GoblinAddon"
ICON_PNG = "icons/goblinaddon.png"   # PyInstaller makes .ico (Windows) / .icns (Mac) from it (Pillow)

datas = [
    ("qml", "qml"),                          # the window (QML, qml/Goblin)
    ("editor", "editor"),                    # the editor (Monaco in WebEngine)
    ("vendor/luacheck", "vendor/luacheck"),  # the bundled luacheck (gcpanel/luacheck_run.py)
    ("gcpanel/lang", "gcpanel/lang"),        # the languages
    ("gcpanel/accents.json", "gcpanel"),     # the accent colours
    ("helper", "helper"),
    ("aiskills", "aiskills"),                # the AI's skills (gcpanel/claude_run.py: --plugin-dir / the system text)                    # the helper addon (gcpanel/helper.py) – installed in AddOns on request
    ("icons", "icons"),
    ("fonts", "fonts"),                      # the fonts (goblinaddon.py, editor/index.html) + the licences (OFL)
]
if os.path.isfile("gcpanel/version.txt"):     # written by the build on GitHub (build.yml) – the version update.py compares
    datas.append(("gcpanel/version.txt", "gcpanel"))

a = Analysis(
    ["goblinaddon.py"],
    datas=datas,
    hiddenimports=["lupa.lua54", "certifi"],  # luacheck_run (Lua 5.4); net.py (root certificates)
    excludes=["tkinter", "gi", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSensors", "PySide6.QtSerialPort"],
)

# ── Smaller program: PySide6 includes all of Qt's QML modules, but the window only uses QtQuick (+ Dialogs, Shapes,
# Window) and QtWebEngine (the editor). What is never loaded is removed. Languages: only English and Swedish
# (gcpanel/lang). Tested: the guide, the overview and the editor with luacheck in the built program.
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
    # Mac: QtCharts.framework/… instead of libQt6Charts.so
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
    console=False,          # no console window (Windows) – luacheck (--luacheck) still writes to the pipe
    upx=False,              # UPX breaks the Qt libraries and triggers antivirus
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
