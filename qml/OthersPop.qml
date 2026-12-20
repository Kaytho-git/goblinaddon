// Lua errors in someone else's addon (gcpanel/bugs.py others): not the user's to fix, but worth knowing – the report
// (addon and version from its toc, WoW version, message, stack, locals) is copied and sent to the developer.
// "Hide" hides the errors that exist now (new ones show again), like Fixed for the user's own addons.
import QtQuick
import "Goblin" as G

Pop {
    id: op
    property string folder
    readonly property var group: (JSON.parse(backend.otherBugs))[folder] || null
    readonly property var info: group ? group.info : ({})
    readonly property int count: group ? group.errors.length : 0
    property string report: ""
    title: (info.title || folder) + (info.version ? "  " + info.version : "")
    sub: (folder === "(Blizzard)" ? qsTr("Only Blizzard's own files are in these errors – often an addon causes them (taint).")
          : qsTr("Not one of your addons. Copy the report and send it to its developer."))
         + (info.author ? " " + qsTr("By %1.").arg(info.author) : "")
    boxW: 900
    boxH: 640
    function show(f) {
        folder = f;
        report = backend.otherReport(f);
        statusText = count === 1 ? qsTr("1 Lua error.") : qsTr("%1 Lua errors.").arg(count);
        statusColor = "#8B98AD";
        open();
        flick.contentY = 0;
    }
    onCountChanged: if (visible) { report = backend.otherReport(folder); if (!count) close(); }

    Flickable {
        id: flick
        anchors.fill: parent
        rightMargin: 16
        clip: true
        contentHeight: reportText.contentHeight + 8
        boundsBehavior: Flickable.StopAtBounds
        G.FastWheel { flick: flick }
        TextEdit {
            id: reportText
            width: flick.width - flick.rightMargin
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            text: op.report
            color: "#D9E0EA"
            selectionColor: accent.color
            selectedTextColor: accent.on
            font.family: "IBM Plex Mono"
            font.pixelSize: G.Type.meta + 1
        }
    }
    Scroll { flick: flick }

    buttons: [
        Btn {
            visible: !!op.info.website
            implicitHeight: 36
            text: qsTr("Open its page")
            onClicked: backend.openUrl(op.info.website)
        },
        Btn {
            implicitHeight: 36
            text: qsTr("Hide")
            onClicked: { backend.otherDismiss(op.folder); op.close(); }
        },
        Btn {
            primary: true
            implicitHeight: 36
            text: qsTr("Copy the report")
            onClicked: { backend.copyText(op.report); op.statusText = qsTr("Copied – paste it where the developer takes bug reports."); op.statusColor = "#4CB782"; }
        }
    ]
}
