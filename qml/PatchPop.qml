// Update to patch: at the top what has changed (the API check, apicheck.py, and the AI report if asked for),
// then the toc number in all addons (script, previewed) and, if chosen, the AI fixing the addons affected,
// one at a time (the answer in the addon's chat; may not tag, commit or push). Also opened from the notification.
import QtQuick
import "Goblin" as G

Pop {
    id: pat
    property var info: ({})
    readonly property var api: JSON.parse(backend.apiCheck)
    readonly property int targets: api.targets ? api.targets.length : 0
    Connections {
        target: backend
        function onApiCheckChanged() { if (pat.visible) pat.info = JSON.parse(backend.patchPreview()); }
    }
    signal started(bool ai)
    title: qsTr("Update to the latest patch")
    sub: qsTr("Game build: %1 → Interface %2. The toc number is added last among the retail numbers (at most %3; Forever is left alone). Nothing is committed or tagged – you do that with Push/Release after trying it in the game.")
         .arg(info.build || "?").arg(backend.interface).arg(info.max || 3)
    boxH: 720
    function show() {
        info = JSON.parse(backend.patchPreview());
        aiBox.checked = targets > 0;
        statusText = info.count ? qsTr("%1 addon(s) get a new toc number.").arg(info.count) : "";
        open();
    }
    RichView {
        anchors { top: parent.top; left: parent.left; right: parent.right; bottom: apiRow.top; bottomMargin: 12 }
        html: pat.info.html || ""
    }
    // the API check and the AI report (api.available: the check can always run)
    Row {
        id: apiRow
        anchors { bottom: aiRow.top; bottomMargin: 14 }
        spacing: 8
        height: pat.api.available ? 32 : 0
        visible: pat.api.available
        Btn {
            soft: true
            text: pat.api.reportRunning ? qsTr("Stop") : qsTr("Ask %1 to look at what changed and how it affects my addons").arg(backend.aiName)
            onClicked: pat.api.reportRunning ? backend.stopPatchReport() : backend.askPatchReport()
        }
        Btn {
            soft: true
            enabledState: !pat.api.running
            text: pat.api.running ? qsTr("Checking …") : qsTr("Check again")
            onClicked: if (!pat.api.running) backend.recheckApi()
        }
    }
    Row {
        id: aiRow
        anchors.bottom: parent.bottom
        width: parent.width
        spacing: 10
        G.CheckSquare {
            id: aiBox; v2: true; size: 18; y: 2; visible: pat.targets > 0
            MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: aiBox.checked = !aiBox.checked }
        }
        Text {
            width: parent.width - 30
            wrapMode: Text.Wrap
            text: pat.targets === 0 ? qsTr("No addon is affected – nothing for %1 to fix.").arg(backend.aiName)
                : pat.targets < (pat.api.all || 0) ? qsTr("Then let %1 fix the affected addons: %2 (in the repo, one at a time, the answer in the addon's chat; may not tag, commit or push)").arg(backend.aiName).arg(pat.api.targets.join(", "))
                : qsTr("Then let %1 look for API changes in each addon (in the repo, one at a time, the answer in the addon's chat; may not tag, commit or push)").arg(backend.aiName)
            color: "#E6ECF5"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
            MouseArea { anchors.fill: parent; enabled: pat.targets > 0; cursorShape: Qt.PointingHandCursor; onClicked: aiBox.checked = !aiBox.checked }
        }
    }
    buttons: [
        Btn { soft: true; implicitHeight: 36; text: qsTr("Cancel"); onClicked: pat.close() },
        Btn {
            primary: true
            implicitHeight: 36
            text: qsTr("Run")
            onClicked: {
                const ai = aiBox.checked && pat.targets > 0;
                backend.runPatch(ai);
                pat.started(ai);
                pat.close();
            }
        }
    ]
}
