// Update of GoblinAddon itself (gcpanel/update.py): what is new on GitHub, then Update.
// Source: commits that are not here (title + body), the plan (git pull --ff-only) shown first, then restart.
// Prebuilt: the releases newer than this version; Update downloads, checks and unpacks it next to the program
// (gcpanel/selfupdate.py, shown first), Restart now swaps the folders. Where it cannot (no write access): Download.
import QtQuick
import "Goblin" as G

Pop {
    id: up
    readonly property var info: JSON.parse(backend.updateInfo)
    readonly property bool git: info.kind === "git"
    property var planInfo: ({ "ok": false, "text": "" })
    property string phase: ""        // "" | "running" | "done" | "failed"
    property var result: ({})
    property real got: 0             // the download (selfupdate.py)
    property real total: 0
    title: qsTr("Update GoblinAddon")
    sub: !info.available ? qsTr("GoblinAddon is up to date (%1).").arg(info.current || "?")
         : git ? qsTr("%1 new on GitHub since your version (%2).").arg(info.changes.length).arg(info.current || "?")
         : qsTr("Version %1 is out – you have %2.").arg(info.latest).arg(info.current || "?")
    boxW: 860
    boxH: 760
    locked: phase === "running"
    onInfoChanged: if (visible && phase === "") planInfo = JSON.parse(backend.updatePlan())   // Check again
    function show() {
        phase = "";
        result = {};
        got = 0;
        total = 0;
        planInfo = JSON.parse(backend.updatePlan());
        open();
    }
    function when(v) {
        const d = typeof v === "number" ? new Date(v * 1000) : new Date(v);
        return isNaN(d.getTime()) ? "" : d.toLocaleDateString(Qt.locale(), "yyyy-MM-dd");
    }
    Connections {
        target: backend
        function onUpdateProgress(done, size) { up.got = done; up.total = size; }
        function onUpdateApplied(j) {
            up.result = JSON.parse(j);
            up.phase = up.result.ok ? "done" : "failed";
        }
    }

    Flickable {
        id: fl
        anchors.fill: parent
        clip: true
        contentHeight: col.height
        boundsBehavior: Flickable.StopAtBounds
        G.FastWheel { flick: fl }
        Column {
            id: col
            width: fl.width - 20
            spacing: 18
            // ── what is new, newest first ──
            Repeater {
                model: up.info.changes || []
                Column {
                    required property var modelData
                    width: col.width
                    spacing: 4
                    Row {
                        spacing: 10
                        Text {
                            text: modelData.title
                            color: "#E6ECF5"
                            font.family: "IBM Plex Sans"
                            font.weight: Font.DemiBold
                            font.pixelSize: G.Type.body
                        }
                        Text {
                            anchors.baseline: parent.children[0].baseline
                            text: up.when(modelData.when)
                            color: "#566173"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                    }
                    Text {
                        visible: text !== ""
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: modelData.body
                        color: "#AEB8C7"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.small
                        lineHeight: 1.15
                    }
                }
            }
            Text {
                visible: !!up.info.error
                width: col.width
                wrapMode: Text.Wrap
                text: up.info.error || ""
                color: "#E5A50A"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
            // ── source: the plan that runs (CLAUDE.md: everything that changes something is shown first) ──
            Rectangle {
                visible: up.info.available === true && up.phase === "" && up.planInfo.text !== ""
                width: col.width
                height: planText.implicitHeight + 24
                radius: 6
                color: "#0B0F15"
                Text {
                    id: planText
                    x: 12
                    y: 12
                    width: parent.width - 24
                    wrapMode: Text.Wrap
                    text: up.planInfo.text
                    color: "#8B98AD"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.small
                }
            }
            // ── afterwards ──
            Text {
                visible: up.phase === "failed"
                width: col.width
                wrapMode: Text.Wrap
                text: up.result.log || ""
                color: accent.errorBright
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.small
            }
            Column {
                visible: up.phase === "done" && !!up.result.pip
                width: col.width
                spacing: 8
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: qsTr("The update needs new Python packages. Run this once before restarting:")
                    color: "#E5A50A"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Row {
                    spacing: 8
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: up.result.command || ""
                        color: "#D9E0EA"
                        font.family: "IBM Plex Mono"
                        font.pixelSize: G.Type.small
                    }
                    Btn { soft: true; text: qsTr("Copy"); onClicked: backend.copyText(up.result.command) }
                }
            }
            Text {
                visible: !up.git && up.info.available === true && !up.planInfo.ok
                width: col.width
                wrapMode: Text.Wrap
                text: qsTr("Download opens the new version in the browser. Unpack it and replace the old GoblinAddon – your settings and addons are kept (they are not stored next to the program).")
                color: "#8B98AD"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
        }
    }
    G.FlatScrollBar { flick: fl; margin: 0; trackColor: "transparent" }

    statusText: phase === "running" ? (total > 0 ? qsTr("Downloading … %1 % (%2 of %3 MB)").arg(Math.floor(got * 100 / total)).arg(Math.round(got / 1e6)).arg(Math.round(total / 1e6)) : qsTr("Updating …"))
                : phase === "done" ? (git ? qsTr("Updated – restart to use the new version.") : qsTr("Ready – Restart now puts the new version in place and starts it."))
                : info.checking ? qsTr("Checking …") : ""
    buttons: [
        Btn {
            soft: true
            visible: up.phase === "" && !up.info.checking
            text: qsTr("Check again")
            onClicked: backend.checkUpdate()
        },
        Btn {
            visible: up.info.available === true && up.phase === "" && (up.git || up.planInfo.ok)
            primary: true
            enabledState: up.planInfo.ok
            text: qsTr("Update")
            onClicked: { up.phase = "running"; backend.applyUpdate(); }
        },
        Btn {
            visible: up.phase === "done"
            primary: true
            text: qsTr("Restart now")
            onClicked: backend.restartApp()
        },
        Btn {
            visible: !up.git && up.info.available === true && !up.planInfo.ok
            primary: true
            text: qsTr("Download")
            onClicked: backend.openUpdateDownload()
        },
        Btn { soft: true; visible: up.phase !== "running"; text: qsTr("Close"); onClicked: up.close() }
    ]
}
