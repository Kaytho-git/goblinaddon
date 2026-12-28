// The list on the left is the overview (variant B, Dec 2026 – the window is up all the time, so calm and dense):
// the header (+ new addon, ↻ fetch, settings), search, one line about WoW/toc/GitHub, the patch check while it runs, and
// the addons in two groups: NEEDS SOMETHING first, then DONE. A row = icon, name, version, latest commit (or
// Claude's latest step) and on the right the state in colour – or just the date when everything is done.
import QtQuick
import QtQuick.Shapes
import "Goblin" as G
import "status.js" as S
import "rows.js" as Rows

Rectangle {
    id: menu
    property var addons: []
    property var busy: []
    property var running: []
    property var activity: ({})
    property var icons: ({})
    property string current: ""
    property string interfaceNo
    property real fetchedAt: 0
    property var patch: ({})
    signal picked(string name)
    signal action(string what)

    readonly property bool moving: typeof look !== "undefined" && !!look && look.motion === true
    property real now: Date.now()
    Timer { interval: 30000; running: true; repeat: true; onTriggered: menu.now = Date.now() }

    // the addons being read, shown only when it takes a while: after every save and AI run one is reread in half a second,
    // and a ring and "reading (1)" that come and go that fast look like a blink
    property var slowBusy: []
    onBusyChanged: {
        if (!busy.length) { slowTimer.stop(); slowBusy = []; }
        else if (slowBusy.length) slowBusy = busy;
        else if (!slowTimer.running) slowTimer.start();
    }
    Timer { id: slowTimer; interval: 1200; onTriggered: menu.slowBusy = menu.busy }

    readonly property string query: search.text.trim().toLowerCase()
    readonly property var shown: addons.filter(a => query === "" || a.name.toLowerCase().indexOf(query) >= 0)
    readonly property var need: shown.filter(a => S.needs(a, interfaceNo))
    readonly property var done: shown.filter(a => !S.needs(a, interfaceNo))
    readonly property var rows: (need.length ? [{ "kind": "group", "title": qsTr("NEEDS SOMETHING"), "count": need.length }] : [])
        .concat(need.map(a => ({ "kind": "addon", "a": a })))
        .concat(done.length ? [{ "kind": "group", "title": need.length ? qsTr("DONE") : qsTr("ALL DONE"), "count": done.length }] : [])
        .concat(done.map(a => ({ "kind": "addon", "a": a })))
        .concat(others.length ? [{ "kind": "group", "title": qsTr("ERRORS IN OTHER ADDONS"), "count": others.length }] : [])
        .concat(others.map(o => ({ "kind": "other", "o": o })))
    // errors in addons that are not in the list (gcpanel/bugs.py others): to send to their developer
    readonly property var others: {
        const d = JSON.parse(backend.otherBugs || "{}");
        return Object.keys(d).map(k => ({ "folder": k, "title": d[k].info.title || k, "version": d[k].info.version || "",
                                           "count": d[k].errors.length }))
            .filter(o => query === "" || o.title.toLowerCase().indexOf(query) >= 0 || o.folder.toLowerCase().indexOf(query) >= 0)
            .sort((x, y) => x.title.localeCompare(y.title));
    }

    onRowsChanged: Rows.sync(rowModel, rows, r => r.kind + ":" + (r.kind === "group" ? r.title : r.kind === "other" ? r.o.folder : r.a.name))

    readonly property int tocLeft: addons.filter(a => a.tocMissing && a.tocMissing.length).length
    readonly property bool allRead: addons.every(a => a.loaded)
    function ago(ms) {
        const s = Math.max(0, Math.round((now - ms) / 1000));
        return s < 60 ? qsTr("just now") : s < 3600 ? qsTr("%1 min ago").arg(Math.floor(s / 60))
             : new Date(ms).toLocaleTimeString(Qt.locale(), "HH:mm");
    }

    component Glyph: Shape {
        id: glyph
        property string path
        property color stroke: "#7D899C"
        width: 24
        height: 24
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: glyph.stroke
            strokeWidth: 1.6
            fillColor: "transparent"
            capStyle: ShapePath.SquareCap
            joinStyle: ShapePath.MiterJoin
            PathSvg { path: glyph.path }
        }
    }
    component IconButton: Item {
        id: ib
        property string path
        property string tip
        property bool spin: false
        signal clicked()
        width: 32
        height: 32
        Rectangle { anchors.fill: parent; radius: 5; color: ibArea.containsMouse ? "#151B26" : "transparent" }
        Glyph {
            id: ibGlyph
            anchors.centerIn: parent
            scale: 0.8
            path: ib.path
            stroke: ibArea.containsMouse ? accent.text : "#7D899C"
            RotationAnimation on rotation {
                running: ib.spin
                from: 0
                to: 360
                duration: 1200
                loops: Animation.Infinite
                onRunningChanged: if (!running) ibGlyph.rotation = 0
            }
        }
        MouseArea { id: ibArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: ib.clicked() }
    }

    // ── huvudet ──
    Item {
        id: head
        width: parent.width
        height: 60
        Image {
            id: logo
            x: 16
            anchors.verticalCenter: parent.verticalCenter
            source: appIconUrl
            sourceSize: Qt.size(56, 56)
            width: 28
            height: 28
            smooth: true
            mipmap: true
        }
        Text {
            anchors { left: logo.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
            text: "GoblinAddon"
            color: "#E6ECF5"
            font.family: "Chakra Petch"
            font.weight: Font.DemiBold
            font.pixelSize: 17
            font.letterSpacing: 0.5
        }
        Row {
            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 2
            IconButton { path: "M12 5v14M5 12h14"; onClicked: menu.action("newaddon") }
            IconButton { path: "M13 3L5 14h6l-1 7 8-11h-6l1-7z"; onClicked: menu.action("patch") }   // the patch check (like the strip's lightning bolt)
            IconButton {
                path: "M19 12a7 7 0 1 1-2.05-4.95M19 4v4h-4"
                spin: menu.busy.length > 0
                opacity: menu.busy.length ? 0.5 : 1
                onClicked: if (!menu.busy.length) menu.action("fetch")
            }
            IconButton { path: "M4 7h9M17 7h3M15 4.5v5M4 12h3M11 12h9M9 9.5v5M4 17h11M19 17h1M17 14.5v5"; onClicked: menu.action("settings") }
            IconButton { path: "M14 6l-6 6 6 6M19 6l-6 6 6 6"; onClicked: menu.action("collapse") }   // collapse to the icon strip
        }
    }

    // ── new version of GoblinAddon on GitHub (update.py) – shows only then ──
    readonly property var upd: JSON.parse(backend.updateInfo)
    Item {
        id: updRow
        anchors { top: head.bottom; left: parent.left; right: parent.right }
        height: menu.upd.available ? 40 : 0
        visible: menu.upd.available === true
        Btn {
            anchors { left: parent.left; leftMargin: 14; right: parent.right; rightMargin: 14; top: parent.top }
            primary: true
            text: qsTr("Update GoblinAddon – %1 new").arg((menu.upd.changes || []).length)
            onClicked: menu.action("update")
        }
    }

    // ── the mode: Create with AI (only the chat; Files to open/change) / Code yourself (the editor; with AI = the chat beside it)
    //    – one choice for the whole window ──
    Row {
        id: modeRow
        anchors { top: updRow.bottom; left: parent.left; leftMargin: 14 }
        spacing: 4
        Repeater {
            model: [["ai", qsTr("Create with AI")], ["code", qsTr("Code yourself")]]
            Btn {
                required property var modelData
                implicitHeight: 30
                selected: backend.workMode === modelData[0]
                text: modelData[1]
                onClicked: backend.setWorkMode(modelData[0])
            }
        }
        // Code yourself: AI connected = the chat beside the editor (and the AI options in the right-click); off = only the editor
        Btn {
            visible: backend.workMode === "code"
            implicitHeight: 30
            text: backend.aiConnected ? "✓ " + qsTr("With AI") : qsTr("Without AI")
            soft: !backend.aiConnected
            onClicked: backend.setAiConnected(!backend.aiConnected)
        }
    }

    // ── search ──
    G.FlatField {
        id: search
        v2: true
        v2Color: "#11161F"
        anchors { top: modeRow.bottom; topMargin: 10; left: parent.left; right: parent.right; leftMargin: 14; rightMargin: 14 }
        height: 34
        fontSize: G.Type.small
        hint: qsTr("Search addon …")
        Keys.onEscapePressed: text = ""
    }

    // ── WoW, toc and GitHub on one line; the toc part opens the patch update ──
    Item {
        id: infoRow
        clip: true   // never runs into the addon page
        anchors { top: search.bottom; topMargin: 10; left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 16 }
        height: 18
        Row {
            spacing: 0
            anchors.verticalCenter: parent.verticalCenter
            Text {
                text: backend.wowLine.startsWith("WoW ") ? backend.wowLine.split(" · ")[0] + " · " : ""
                color: "#566173"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta
            }
            Text {
                id: tocText
                text: !menu.allRead ? qsTr("reading toc …") : menu.tocLeft ? qsTr("%1 lack %2 · Update").arg(menu.tocLeft).arg(menu.interfaceNo)
                    : qsTr("all toc %1 ✓").arg(menu.interfaceNo)
                color: menu.tocLeft ? accent.text : tocArea.containsMouse ? "#C9D2DE" : "#566173"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta
                font.underline: tocArea.containsMouse
                MouseArea { id: tocArea; anchors { fill: parent; margins: -4 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: menu.action("patch") }
            }
            // the helper addon (gcpanel/helper.py), only when installed: ✓, or "update" in accent → the update plan.
            // The separator is its own grey text, so only the word is the link (no underline: lighter on hover).
            Row {
                id: helperRow
                readonly property var st: JSON.parse(backend.helperInfo || "{}")
                readonly property bool old: st.status === "outdated"
                visible: st.status === "current" || old
                Text {
                    text: " · "
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
                Text {
                    text: helperRow.old ? qsTr("Helper: update") : qsTr("Helper ✓")
                    color: helperRow.old ? (helperArea.containsMouse ? Qt.lighter(accent.text, 1.25) : accent.text)
                         : helperArea.containsMouse ? "#C9D2DE" : "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                    MouseArea {
                        id: helperArea
                        anchors { fill: parent; margins: -4 }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: menu.action(helperRow.old ? "helper" : "settings")
                    }
                }
            }
            Text {
                text: menu.slowBusy.length ? " · " + qsTr("reading (%1)").arg(menu.slowBusy.length) : menu.fetchedAt > 0 ? " · " + qsTr("fetched %1").arg(menu.ago(menu.fetchedAt)) : " · " + qsTr("not fetched")
                color: "#566173"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta
            }
        }
    }

    // ── the patch check while it runs ──
    Item {
        id: patchRow
        readonly property int total: menu.patch.total || 0
        readonly property int doneN: total - (menu.patch.left || 0)
        visible: total > 0 && backend.patchLine !== ""
        anchors { top: infoRow.bottom; topMargin: visible ? 10 : 0; left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 16 }
        height: visible ? 30 : 0
        Text {
            width: parent.width
            elide: Text.ElideRight
            text: qsTr("Patch check %1 of %2").arg(patchRow.doneN).arg(patchRow.total) + (menu.patch.current ? " · " + menu.patch.current : "")
            color: accent.text
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.meta + 1
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 3
            color: "#161D29"
            Rectangle {
                height: parent.height
                width: parent.width * (patchRow.total ? patchRow.doneN / patchRow.total : 0)
                color: accent.color
                G.Glide on width {}
            }
        }
    }

    Rectangle { id: rule; anchors { top: patchRow.bottom; topMargin: 12 } width: parent.width; height: 1; color: "#161D29" }

    // ── raderna ──
    ListView {
        id: list
        anchors { top: rule.bottom; bottom: parent.bottom }
        width: parent.width
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: ListModel { id: rowModel }
        G.FastWheel { flick: list }
        delegate: Loader {
            required property string d
            readonly property var modelData: JSON.parse(d)
            width: list.width - (bar.needed ? 8 : 0)
            sourceComponent: modelData.kind === "group" ? groupRow : modelData.kind === "other" ? otherRow : addonRow
            property var row: modelData
        }
        footer: Text {
            visible: menu.shown.length === 0
            x: 16
            topPadding: 16
            width: list.width - 32
            wrapMode: Text.Wrap
            text: menu.addons.length === 0 ? qsTr("No addons yet. Press + to make a new one.") : qsTr("No addon by that name.")
            color: "#566173"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
    }
    Scroll { id: bar; flick: list }

    Component {
        id: groupRow
        Item {
            height: 34
            Text {
                x: 16
                anchors { bottom: parent.bottom; bottomMargin: 6 }
                text: row.title + "  ·  " + row.count
                color: "#566173"
                font.family: "Chakra Petch"
                font.weight: Font.DemiBold
                font.pixelSize: 11
                font.letterSpacing: 1.6
            }
        }
    }
    Component {
        id: otherRow
        Rectangle {
            id: orow
            readonly property var o: row.o
            width: parent ? parent.width : 0
            height: 34
            color: oArea.containsMouse ? "#0F141C" : "transparent"
            Text {
                x: 16
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - x - oCount.width - 28
                elide: Text.ElideRight
                text: orow.o.folder === "(Blizzard)" ? qsTr("Blizzard's own files") : orow.o.folder === "(?)" ? qsTr("Unknown addon") : orow.o.title
                color: oArea.containsMouse ? "#C9D2DE" : "#8B98AD"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.meta + 1
            }
            Text {
                id: oCount
                anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                text: orow.o.count === 1 ? qsTr("1 error") : qsTr("%1 errors").arg(orow.o.count)
                color: accent.errorBright
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.meta + 1
            }
            MouseArea {
                id: oArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: menu.action("other:" + orow.o.folder)
            }
        }
    }
    Component {
        id: addonRow
        Rectangle {
            id: ar
            readonly property var a: row.a
            readonly property bool on: menu.current === a.name
            readonly property bool hot: arArea.containsMouse
            readonly property bool working: menu.running.indexOf(a.name) >= 0
            readonly property bool reading: menu.slowBusy.indexOf(a.name) >= 0
            readonly property var items: S.items(a, menu.interfaceNo)
            readonly property var act: menu.activity[a.name]
            readonly property var last: a.recent && a.recent.length ? a.recent[0] : null
            width: parent ? parent.width : 0
            height: 52
            color: on ? "#141A25" : hot ? "#0F141C" : "transparent"
            Behavior on color { enabled: menu.moving; ColorAnimation { duration: 140 } }
            Rectangle { visible: ar.on; width: 2; height: parent.height; color: accent.color }
            AddonIcon {
                x: 16
                anchors.verticalCenter: parent.verticalCenter
                side: 26
                name: ar.a.name
                source: menu.icons[ar.a.name] || ""
                opacity: ar.a.loaded ? 1 : 0.5
            }
            // row 1: name … version
            Text {
                id: nameText
                x: 52
                y: 9
                width: parent.width - x - verText.width - 24
                elide: Text.ElideRight
                text: ar.a.name
                color: "#E6ECF5"
                font.family: "IBM Plex Sans"
                font.weight: ar.on ? Font.Medium : Font.Normal
                font.pixelSize: G.Type.small + 1
            }
            Text {
                id: verText
                anchors { right: parent.right; rightMargin: 16; baseline: nameText.baseline }
                text: ar.a.version || ""
                color: "#566173"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta
            }
            // row 2: Claude's step or latest commit … the state or the date
            G.FadeText {
                x: 52
                y: 29
                width: parent.width - x - stateText.width - (ring.visible ? 20 : 0) - 26
                elide: Text.ElideRight
                value: ar.act ? backend.aiName + ": " + ar.act.last : !ar.a.loaded ? qsTr("reading …") : ar.last ? ar.last[2] : ""
                color: ar.act ? accent.text : "#7D899C"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.meta + 1
            }
            Text {
                id: stateText
                anchors { right: parent.right; rightMargin: 16 }
                y: 30
                text: ar.items.length ? ar.items[0][0] + (ar.items.length > 1 ? " +" + (ar.items.length - 1) : "")
                    : ar.last ? S.shortDate(ar.last[1]) : ""
                color: ar.items.length ? S.color(ar.items[0][2], accent) : "#566173"
                font.family: ar.items.length ? "IBM Plex Sans" : "IBM Plex Mono"
                font.pixelSize: G.Type.meta + (ar.items.length ? 1 : 0)
            }
            G.Ring {
                id: ring
                anchors { right: stateText.left; rightMargin: 8; verticalCenter: stateText.verticalCenter }
                visible: ar.working || ar.reading
                layer.enabled: true   // a Shape ignores the list's clip – as a texture it respects it
                layer.smooth: true
                side: 12
                stroke: 2
                value: 0.3
                color: ar.working ? accent.color : "#7D899C"
                RotationAnimation on rotation {
                    running: ring.visible
                    from: 0
                    to: 360
                    duration: ar.working ? 900 : 1400
                    loops: Animation.Infinite
                }
            }
            MouseArea {
                id: arArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: (m) => {
                    if (m.button === Qt.RightButton)
                        rowMenu.popup(arArea, m.x, m.y, [{ "id": "remove:" + ar.a.name, "text": qsTr("Remove from GoblinAddon …") }]);
                    else
                        menu.picked(ar.a.name);
                }
            }
        }
    }

    // right-click on an addon: Remove (the plan removeaddon in PlanPop)
    ContextMenu {
        id: rowMenu
        overlay: menu
        onPicked: (id) => { if (id.indexOf("remove:") === 0) menu.action("removeaddon:" + id.slice(7)); }
    }
}
