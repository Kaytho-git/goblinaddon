// Fetch my addons from GitHub (gcpanel/importer.py): reads the repos on the account (only those with a .toc), the user
// ticks, "Show what happens" gives the plan (clone, link, entries in the registry) and the button runs exactly that.
// Opened after the guide the first time (with GitHub) and from Settings.
import QtQuick
import "Goblin" as G

Pop {
    id: ip
    property var scan: null              // importer.scan(): {user, addons: [...], skipped, test}
    property var picked: ({})            // repo -> true
    property string phase: ""            // scanning | choose | planning | ready | running | done
    property string html: ""
    property bool ok: false
    property bool fresh: false
    property int token: -1
    readonly property var rows: scan ? scan.addons : []
    readonly property int count: Object.keys(picked).filter(k => picked[k]).length
    title: qsTr("Fetch my addons from GitHub")
    sub: scan && scan.user ? qsTr("The repos on %1 that are WoW addons (they have a .toc). Tick the ones you want in the list.").arg(scan.user)
                           : qsTr("Reads the repos on your GitHub account.")
    boxW: 900
    boxH: 780
    locked: phase === "running"

    function show() {
        scan = null;
        picked = ({});
        html = "";
        phase = "scanning";
        statusText = qsTr("Reading your repos on GitHub …");
        statusColor = "#8B98AD";
        open();
        backend.importScan();
    }
    function toggle(repo) {
        const p = Object.assign({}, picked);
        p[repo] = !p[repo];
        picked = p;
        stale();
    }
    function stale() {
        fresh = false;
        if (html !== "" && phase !== "done") {
            statusText = qsTr("Changed – show it again before you run.");
            statusColor = "#E5A50A";
        }
    }
    function makePlan() {
        phase = "planning";
        statusText = qsTr("Working out the plan …");
        statusColor = "#8B98AD";
        token = backend.makePlan("import", "", JSON.stringify({ "repos": Object.keys(picked).filter(k => picked[k]) }));
    }
    function stateText(r) {
        if (r.state === "listed") return qsTr("already in the list");
        if (r.state === "local") return qsTr("already in AddOns – connected");
        return qsTr("cloned to %1").arg(r.path);
    }

    Connections {
        target: backend
        function onImportScanned(json) {
            if (!ip.visible) return;
            const d = JSON.parse(json);
            if (d.error) {
                ip.phase = "";
                ip.statusText = d.error;
                ip.statusColor = accent.errorBright;
                return;
            }
            ip.scan = d;
            const p = {};
            for (const r of d.addons) if (r.state !== "listed") p[r.repo] = true;
            ip.picked = p;
            ip.phase = "choose";
            ip.statusText = d.addons.length ? qsTr("%1 addons found, %2 other repos skipped.").arg(d.addons.length).arg(d.skipped)
                                            : qsTr("No repos with a .toc on the account.");
            ip.statusColor = "#8B98AD";
        }
        function onPlanReady(t, json) {
            if (t !== ip.token) return;
            const d = JSON.parse(json);
            ip.html = d.html;
            ip.ok = d.ok;
            ip.fresh = true;
            ip.phase = "ready";
            ip.statusText = d.ok ? qsTr("Nothing has been done yet.") : qsTr("Cannot run – see STOP.");
            ip.statusColor = d.ok ? "#8B98AD" : accent.errorBright;
        }
        function onPlanDone(t, json) {
            if (t !== ip.token) return;
            const d = JSON.parse(json);
            ip.html = d.html;
            ip.phase = "done";
            ip.statusText = d.ok ? qsTr("Done – the addons are in the list.") : qsTr("Failed – nothing more was done after the error.");
            ip.statusColor = d.ok ? "#4CB782" : accent.errorBright;
            backend.planFinished(json);
        }
    }

    // ── the repos (left) | the plan (right) ──
    Item {
        anchors.fill: parent
        Flickable {
            id: list
            width: Math.floor(parent.width * 0.48)
            height: parent.height
            contentHeight: listCol.height
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            G.FastWheel { flick: list }
            Column {
                id: listCol
                width: list.width - 12
                spacing: 2
                Text {
                    visible: !!(ip.scan && ip.scan.test)
                    width: parent.width
                    wrapMode: Text.Wrap
                    bottomPadding: 8
                    text: qsTr("Test mode: everything is cloned to the test folder; the game's AddOns folder is not touched.")
                    color: "#E3A64B"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Repeater {
                    model: ip.rows
                    Rectangle {
                        required property var modelData
                        readonly property bool done: modelData.state === "listed"
                        width: listCol.width
                        height: rowCol.height + 16
                        radius: 5
                        color: rowArea.containsMouse && !done ? "#151B26" : "transparent"
                        MouseArea {
                            id: rowArea
                            anchors.fill: parent
                            hoverEnabled: true
                            enabled: !parent.done && ip.phase !== "running" && ip.phase !== "done"
                            cursorShape: Qt.PointingHandCursor
                            onClicked: ip.toggle(parent.modelData.repo)
                        }
                        G.CheckSquare {
                            id: box
                            v2: true
                            size: 18
                            x: 8
                            y: 10
                            enabled: false
                            opacity: parent.done ? 0.35 : 1
                            checked: parent.done || !!ip.picked[parent.modelData.repo]
                        }
                        Column {
                            id: rowCol
                            x: 38
                            y: 8
                            width: parent.width - 46
                            spacing: 2
                            Text {
                                width: parent.width
                                elide: Text.ElideRight
                                text: parent.parent.modelData.name
                                      + (parent.parent.modelData.name.toLowerCase() !== parent.parent.modelData.repo.split("/")[1].toLowerCase()
                                         ? "  <font color='#566173'>" + parent.parent.modelData.repo.split("/")[1] + "</font>" : "")
                                textFormat: Text.StyledText
                                color: parent.parent.done ? "#8B98AD" : "#E6ECF5"
                                font.family: "IBM Plex Sans"
                                font.weight: Font.Medium
                                font.pixelSize: G.Type.body
                            }
                            Text {
                                width: parent.width
                                elide: Text.ElideMiddle
                                readonly property var r: parent.parent.modelData
                                text: [ip.stateText(r),
                                       r.toc.length > 1 ? qsTr("%1 toc files").arg(r.toc.length) : "",
                                       r.release ? qsTr("CurseForge") : "",
                                       r.fork ? qsTr("fork of %1").arg(r.parent) : "",
                                       r.archived ? qsTr("archived") : ""].filter(x => x).join(" · ")
                                color: "#566173"
                                font.family: "IBM Plex Sans"
                                font.pixelSize: G.Type.small
                            }
                        }
                    }
                }
            }
        }
        Scroll { flick: list }
        RichView {
            anchors { left: list.right; leftMargin: 16; right: parent.right; top: parent.top; bottom: parent.bottom }
            html: ip.html !== "" ? ip.html
                : "<span style='color:#5C6880'>" + qsTr("Here you see exactly what will be done – nothing happens until you press the button.") + "</span>"
        }
    }

    buttons: [
        Btn {
            soft: true
            implicitHeight: 36
            visible: ip.phase !== "done"
            enabledState: ip.count > 0 && ["choose", "ready"].indexOf(ip.phase) >= 0
            text: qsTr("Show what happens")
            onClicked: ip.makePlan()
        },
        Btn {
            soft: true
            implicitHeight: 36
            visible: ip.phase !== "done" && ip.phase !== "running"
            text: qsTr("Not now")
            onClicked: ip.close()
        },
        Btn {
            primary: true
            implicitHeight: 36
            enabledState: ip.phase === "done" || (ip.fresh && ip.ok && ip.phase === "ready")
            text: ip.phase === "done" ? qsTr("Close") : ip.phase === "running" ? qsTr("Running …")
                : qsTr("Fetch %1 addons").arg(ip.count)
            onClicked: {
                if (ip.phase === "done") { ip.close(); return; }
                ip.phase = "running";
                ip.statusText = qsTr("Cloning … (can take a minute)");
                ip.statusColor = accent.text;
                backend.runPlan(ip.token);
            }
        }
    ]
}
