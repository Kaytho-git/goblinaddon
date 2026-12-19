// GoblinAddon – the user's own WoW addons. Variant B (dec 2026, a calm window that stays open): the list at the left
// is the overview (needs-something first), the chosen addon at the right (status line, tabs Chatt/Filer/Commits/Ändringar).
// Always flat (Levande and the glass were removed dec 2026); a plain dark background (the gradient banded on screen). Pieces: qml/Goblin (a copy of GOBLINCAKES' own), accent/look from gcpanel/look.py.
import QtQuick
import QtQuick.Window
import "Goblin" as G
import "status.js" as S

Window {
    id: win
    G.Zoom { id: zoomer; win: win; startW: 1320; startH: 860 }

    readonly property int sideW: backend.sideCollapsed ? 56 : 380   // ihopfälld = ikonremsan (Rail.qml)
    readonly property color softColor: "#080B10"

    width: zoomer.startWidth
    height: zoomer.startHeight
    minimumWidth: zoomer.px(900)
    minimumHeight: zoomer.px(600)
    visible: true
    title: "GoblinAddon"
    color: "#0A0D13"

    // ── state ──
    readonly property var addons: JSON.parse(backend.addons)
    readonly property var busy: JSON.parse(backend.busy)
    readonly property var chats: JSON.parse(backend.chats)
    readonly property var running: JSON.parse(backend.running)
    readonly property var icons: JSON.parse(backend.icons)
    // "addon:<namn>"; allt annat (t.ex. "overview" från provbilden) = den första som behöver något, annars den första
    property string page: ""
    readonly property var current: {
        const n = page.startsWith("addon:") ? page.slice(6) : "";
        return addons.find(a => a.name === n) || addons.find(a => S.needs(a, backend.interface)) || addons[0] || null;
    }
    property bool closeOk: false     // osparat i editorn: frågan är besvarad, fönstret får stängas
    onClosing: (close) => {
        if (addonPage.unsaved && !win.closeOk) {
            close.accepted = false;
            win.showNormal();
            win.raise();
            addonPage.askClose();
        }
    }
    property string note: ""
    Timer { id: noteTimer; interval: 5000; onTriggered: win.note = "" }
    function say(t) { win.note = t; noteTimer.restart(); }
    // ny patch medan fönstret är öppet (build.py): kort ruta; inforaden i listan visar "N saknar … · Uppdatera"
    Connections {
        target: backend
        function onNewBuild(t) { win.say(t) }
        function onUpdateFound(t) { win.say(t) }   // ny version av GoblinAddon på GitHub (update.py)
        // klick på notisen: fönstret fram (Wayland-token satt av backend) och patchrutan
        function onOpenPatch() {
            if (win.visibility === Window.Minimized || !win.visible) win.showNormal();
            win.raise();
            win.requestActivate();
            win.action("patch");
        }
    }
    // Popuperna: push | release | recent | history | newaddon | patch | settings (files/commits/recent = flikar)
    function action(what) {
        const n = win.current ? win.current.name : "";
        if (what === "push" || what === "release" || what === "dropunreleased" || what === "curseforge" || what === "zip")
            planPop.show(what, n);
        else if (what === "newaddon" || what === "adopt")
            planPop.show(what, "");
        else if (what === "recent")
            addonPage.tab = "diff";
        else if (what === "commits")
            addonPage.tab = "commits";
        else if (what === "files")
            addonPage.tab = "files";
        else if (typeof what === "string" && what.indexOf("goto:") === 0)
            win.page = "addon:" + what.slice(5);
        else if (typeof what === "string" && (what.indexOf("tocadd:") === 0 || what.indexOf("tocremove:") === 0)) {
            const i = what.indexOf(":");
            planPop.show(what.slice(0, i), n, what.slice(i + 1));
        }
        else if (typeof what === "string" && what.indexOf("rollback:") === 0)
            planPop.show("rollback", n, what.slice(9));   // commiten att gå tillbaka till (fliken Commits)
        else if (typeof what === "string" && what.indexOf("removeaddon:") === 0)
            planPop.show("removeaddon", what.slice(12));
        else if (typeof what === "string" && what.indexOf("newfile:") === 0)
            planPop.show("newfile", n, what.slice(8));   // mappen den nya filen föreslås i
        else if (typeof what === "string" && what.indexOf("replace:") === 0)
            planPop.show("replace", n, what.slice(8));   // json {query, replace, case, regex, word} (FileList)
        else if (typeof what === "string" && what.indexOf("file:") === 0) {
            addonPage.tab = "files";
            addonPage.openFile(what.slice(5));
        }
        else if (what === "history")
            historyPop.show(n);
        else if (what === "lint")
            lintPop.show(n);
        else if (what === "patch")
            patchPop.show();
        else if (what === "collapse")
            backend.setSideCollapsed(true);
        else if (what === "settings")
            settingsPop.show();
        else if (what === "setup")
            setupPop.show();
        else if (what === "update")
            updatePop.show();
        else if (what === "fetch") {
            backend.refresh(true);
            win.say(qsTr("Fetching from GitHub and rereading all addons …"));
        }
    }
    // ── listan (översikten) ──
    AddonList {
        id: side
        visible: !backend.sideCollapsed
        width: win.sideW
        height: parent.height
        color: win.softColor
        addons: win.addons
        busy: win.busy
        running: win.running
        activity: JSON.parse(backend.activity)
        icons: win.icons
        current: win.current ? win.current.name : ""
        interfaceNo: backend.interface
        fetchedAt: backend.fetchedAt
        patch: JSON.parse(backend.patchProgress)
        onPicked: n => win.page = "addon:" + n
        onAction: what => win.action(what)
    }
    Rail {
        visible: backend.sideCollapsed
        z: 2   // namnrutan hamnar över addonsidan
        width: win.sideW
        height: parent.height
        color: win.softColor
        addons: win.addons
        icons: win.icons
        running: win.running
        current: win.current ? win.current.name : ""
        interfaceNo: backend.interface
        onPicked: n => win.page = "addon:" + n
        onExpand: backend.setSideCollapsed(false)
        onPatch: win.action("patch")
        onUpdate: win.action("update")
    }
    Rectangle { x: win.sideW; width: 1; height: parent.height; color: "#141A24" }

    // ── den valda addonen ──
    AddonPage {
        id: addonPage
        x: win.sideW + 1
        width: parent.width - x
        height: parent.height
        visible: win.current !== null
        addon: win.current
        icon: win.current ? (win.icons[win.current.name] || "") : ""
        chat: win.current ? (win.chats[win.current.name] || []) : []
        running: win.current !== null && win.running.indexOf(win.current.name) >= 0
        interfaceNo: backend.interface
        onNote: t => win.say(t)
        onAction: what => win.action(what)
        onCloseWindow: { win.closeOk = true; win.close(); }
    }

    // ── korta meddelanden (win.say) och patchraden, nere till höger ──
    Rectangle {
        readonly property string msg: win.note !== "" ? win.note : backend.patchLine
        visible: msg !== ""
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: 32; bottomMargin: 76 }
        width: Math.min(toast.implicitWidth + 28, parent.width - win.sideW - 64)
        height: 36
        radius: 6
        color: "#151B26"
        Rectangle { width: 2; height: parent.height; color: accent.color }
        Text {
            id: toast
            anchors { left: parent.left; leftMargin: 14; right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: parent.msg
            color: "#D9E0EA"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
    }

    // ── popuperna (över allt) ──
    PlanPop {
        id: planPop
        onOpenAddon: n => win.page = "addon:" + n
        onOpenFile: (n, path) => { if (win.current && win.current.name === n) addonPage.openFile(path); }
    }
    HistoryPop {
        id: historyPop
    }
    LintPop {
        id: lintPop
        onOpenAt: (path, line) => { addonPage.tab = "files"; addonPage.openFile(path, line); }
        onAsk: {
            backend.lintAsk(lintPop.name);
            if (addonPage.canSideChat) addonPage.showSideChat(); else addonPage.tab = "chat";
        }
    }
    PatchPop {
        id: patchPop
        onStarted: ai => win.say(ai ? qsTr("Toc written – %1 goes through the addons one at a time.").arg(backend.aiName) : qsTr("Toc written in all addons."))
    }
    SettingsPop {
        id: settingsPop
        onOpenSetup: { settingsPop.close(); setupPop.show(); }
        onOpenImport: { settingsPop.close(); importPop.show(); }
        onOpenUpdate: { settingsPop.close(); updatePop.show(); }
    }
    SetupPop {
        id: setupPop
        onFinished: (github, first) => { if (github && first) importPop.show(); }
    }
    UpdatePop {
        id: updatePop
    }
    ImportPop {
        id: importPop
    }
    Component.onCompleted: if (backend.setupNeeded) setupPop.show()
}
