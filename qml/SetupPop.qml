// The guide at first start (and "Change …" in Settings): the WoW folder, the work folder, the AI (Claude, ChatGPT,
// Gemini or without AI) and GitHub – or only on the computer. With GitHub the first time: then Fetch my addons. gcpanel/setup.py does the work; backend.setupScan searches in a thread. The first time it
// cannot be closed until it is done (there is nothing to show without a WoW folder).
import QtQuick
import QtQuick.Dialogs
import "Goblin" as G

Pop {
    id: sp
    property var scan: null              // {wow: [...], tools: {git, claude, gh}}
    property string wow: ""
    property var wowInfo: ({})
    property bool github: true
    property bool scanning: false
    property string aiPick: "claude"         // claude | codex | gemini | none
    property bool testMode: false
    property string waiting: ""              // the program whose login the guide is waiting for (asks every 3 s)
    property int waitTicks: 0
    function startLogin(tool) {
        backend.openLogin(tool);
        waiting = tool;
        waitTicks = 0;
        statusText = qsTr("Sign in in the terminal – the guide notices by itself when you are done.");
        statusColor = "#8B98AD";
        loginTimer.restart();
    }
    signal finished(bool github, bool first)
    readonly property bool first: backend.setupNeeded
    readonly property var t: scan ? scan.tools : ({})
    readonly property bool gitOk: !!(t.git && t.git.ready)
    readonly property bool ghOk: !!(t.gh && t.gh.ready)
    readonly property bool aiOk: aiPick === "none" || !!(t.ai && t.ai[aiPick] && t.ai[aiPick].ready)
    readonly property bool canFinish: !!wowInfo.ok && gitOk && wsField.text.trim() !== "" && (!github || ghOk) && aiOk
    title: first ? qsTr("Welcome to GoblinAddon") : qsTr("Program settings")
    sub: first ? qsTr("Four things so that the program finds your addons. Nothing changes in the game.")
               : qsTr("The WoW folder, the workspace, the AI and GitHub. Existing addons keep theirs.")
    boxW: 820
    boxH: 800
    locked: first

    function show() {
        const s = JSON.parse(backend.setupState);
        wsField.text = s.workspace || s.defaultWorkspace;
        github = s.github !== "local";
        aiPick = s.ai || "claude";
        testMode = !!s.test;
        pick(s.wowRoot || "");
        open();
        rescan();
    }
    function rescan() {
        scanning = true;
        statusText = qsTr("Looking for WoW and checking the programs …");
        statusColor = "#8B98AD";
        backend.setupScan();
    }
    function pick(path) {
        wowInfo = path ? JSON.parse(backend.checkWow(path)) : ({});
        wow = wowInfo.path || "";
    }
    Connections {
        target: backend
        function onLoginChecked(tool, data) {
            const d = JSON.parse(data);
            if (d.error || !sp.scan) return;
            const sc = Object.assign({}, sp.scan);
            const tl = Object.assign({}, sc.tools);
            if (tool === "gh") tl.gh = d;
            else { const a = Object.assign({}, tl.ai); a[tool] = d; tl.ai = a; }
            sc.tools = tl;
            sp.scan = sc;
            if (d.ready && sp.waiting === tool) {
                sp.waiting = "";
                loginTimer.stop();
                sp.statusText = qsTr("Signed in to %1.").arg(tool === "gh" ? "GitHub" : d.name);
                sp.statusColor = "#4CB782";
                if (tool === "gh") sp.github = true;
            }
        }
        function onSetupScanned(data) {
            sp.scan = JSON.parse(data);
            sp.scanning = false;
            if (!sp.wowInfo.ok && sp.scan.wow.length)
                sp.pick(sp.scan.wow[0]);
            if (sp.github && !sp.ghOk && sp.first)
                sp.github = sp.t.gh && sp.t.gh.installed;   // gh missing entirely: suggest "only on the computer"
            if (sp.first && sp.t.ai && sp.aiPick !== "none" && !sp.t.ai[sp.aiPick].installed) {
                for (const k of ["claude", "codex", "gemini"])      // the first one that exists on the computer
                    if (sp.t.ai[k] && sp.t.ai[k].installed) { sp.aiPick = k; break; }
            }
            sp.statusText = sp.scan.error ? sp.scan.error : "";
        }
    }
    Timer {
        id: loginTimer
        interval: 3000
        repeat: true
        onTriggered: {
            if (!sp.visible || sp.waiting === "" || ++sp.waitTicks > 200) {   // at most 10 minutes
                stop();
                sp.waiting = "";
                return;
            }
            backend.checkLogin(sp.waiting);
        }
    }
    FolderDialog {
        id: wowDialog
        title: qsTr("Choose the World of Warcraft folder (the one with _retail_ in it)")
        onAccepted: sp.pick(backend.localPath(selectedFolder.toString()))
    }
    FolderDialog {
        id: wsDialog
        title: qsTr("Choose workspace")
        onAccepted: wsField.text = backend.localPath(selectedFolder.toString())
    }

    component Heading: Row {
        property string no
        property string title
        property bool done
        spacing: 10
        Rectangle {
            width: 22
            height: 22
            radius: 11
            color: parent.done ? "#1E3A2C" : "#1A2130"
            anchors.verticalCenter: parent.verticalCenter
            Text {
                anchors.centerIn: parent
                text: parent.parent.done ? "✓" : parent.parent.no
                color: parent.parent.done ? "#4CB782" : "#8B98AD"
                font.family: "IBM Plex Sans"
                font.weight: Font.DemiBold
                font.pixelSize: 12
            }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: parent.title
            color: "#E6ECF5"
            font.family: "IBM Plex Sans"
            font.weight: Font.DemiBold
            font.pixelSize: G.Type.body
        }
    }
    component Desc: Text {
        width: parent.width
        leftPadding: 32
        wrapMode: Text.Wrap
        color: "#8B98AD"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.small
    }
    // An AI card: the name, the state (not installed / not logged in / ready) and the button that fixes it
    component AiCard: Rectangle {
        id: card
        property string key
        readonly property var d: key === "none" ? null : (sp.t.ai ? sp.t.ai[key] : null)
        readonly property bool on: sp.aiPick === key
        width: (col.width - 32 - 3 * 8) / 4
        height: 118
        radius: 6
        color: on ? Qt.rgba(accent.color.r, accent.color.g, accent.color.b, 0.10) : cardArea.containsMouse ? "#151B26" : "#11161F"
        border.width: 1
        border.color: on ? accent.color : "#1F2836"
        MouseArea { id: cardArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sp.aiPick = card.key }
        Column {
            x: 12
            y: 10
            width: parent.width - 24
            spacing: 3
            Text {
                text: card.key === "none" ? qsTr("Without AI") : card.d ? card.d.name : ""
                color: card.on ? accent.text : "#E6ECF5"
                font.family: "IBM Plex Sans"
                font.weight: Font.DemiBold
                font.pixelSize: G.Type.body
            }
            Text {
                width: parent.width
                elide: Text.ElideRight
                text: card.key === "none" ? qsTr("Code yourself") : card.d ? card.d.product : ""
                color: "#566173"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                text: card.key === "none" ? qsTr("Editor and git, no chat")
                    : !card.d ? (sp.scanning ? qsTr("Checking …") : "–")
                    : card.d.ready ? "✓ " + (card.d.detail || qsTr("Ready"))
                    : sp.waiting === card.key ? qsTr("Waiting for the sign-in …")
                    : card.d.installed ? qsTr("Not signed in") : qsTr("Not installed")
                color: card.key === "none" ? "#8B98AD" : card.d && card.d.ready ? "#4CB782" : card.d ? "#E3A64B" : "#8B98AD"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
        }
        Btn {
            anchors { left: parent.left; bottom: parent.bottom; margins: 8 }
            visible: !!(card.d && !card.d.ready)
            soft: true
            text: card.d && card.d.installed ? qsTr("Sign in") : qsTr("How to install")
            onClicked: {
                sp.aiPick = card.key;
                if (card.d.installed)
                    sp.startLogin(card.key);
                else
                    Qt.openUrlExternally(card.d.url);
            }
        }
    }
    // A program (gh/git): the state and what to do if it is not ready
    component ToolLine: Row {
        property string tool
        property string label
        readonly property var d: sp.t[tool] || null
        x: 32
        spacing: 10
        height: 32
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: !parent.d ? (sp.scanning ? qsTr("Checking …") : "–")
                : parent.d.ready ? "✓ " + parent.label + (parent.d.detail ? " – " + parent.d.detail : "")
                : sp.waiting === parent.tool ? qsTr("Waiting for the sign-in …")
                : parent.d.installed ? qsTr("%1 is installed but not signed in.").arg(parent.label)
                : qsTr("%1 is not installed.").arg(parent.label)
            color: parent.d && parent.d.ready ? "#4CB782" : parent.d ? "#E3A64B" : "#8B98AD"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        Btn {
            visible: !!(parent.d && parent.d.installed && !parent.d.ready && parent.d.login)
            soft: true
            text: qsTr("Sign in")
            onClicked: sp.startLogin(parent.tool)
        }
        Btn {
            visible: !!(parent.d && !parent.d.installed)
            soft: true
            text: qsTr("How to install")
            onClicked: Qt.openUrlExternally(parent.d.url)
        }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: col.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        G.FastWheel { flick: flick }
        Column {
            id: col
            width: flick.width - 8
            spacing: 10

            LangPicker {}
            Text {
                visible: sp.testMode
                width: parent.width
                wrapMode: Text.Wrap
                text: qsTr("Test mode: a clean installation in its own folder – your usual sign-ins, addons and the game's AddOns folder are not touched.")
                color: "#E3A64B"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
            Item { width: 1; height: 6 }
            // ── 1. WoW ──
            Heading { no: "1"; title: "World of Warcraft"; done: !!sp.wowInfo.ok }
            Desc { text: qsTr("The program reads the game version and puts new addons in the AddOns folder.") }
            Column {
                x: 32
                width: parent.width - 32
                spacing: 6
                Repeater {
                    model: sp.scan ? sp.scan.wow : []
                    Btn {
                        required property string modelData
                        selected: modelData === sp.wow
                        text: modelData
                        onClicked: sp.pick(modelData)
                    }
                }
                Text {
                    visible: !!sp.scan && sp.scan.wow.length === 0 && !sp.wowInfo.ok
                    text: qsTr("Found no WoW folder automatically – choose it yourself.")
                    color: "#E3A64B"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Text {
                    visible: sp.wow !== "" && (!sp.scan || sp.scan.wow.indexOf(sp.wow) < 0)
                    width: parent.width
                    elide: Text.ElideMiddle
                    text: (sp.wowInfo.ok ? "✓ " : "✗ ") + sp.wow + (sp.wowInfo.ok ? "" : " – " + qsTr("not a WoW folder (no .build.info)"))
                    color: sp.wowInfo.ok ? "#4CB782" : accent.errorBright
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Btn { soft: true; text: qsTr("Choose another folder …"); onClicked: wowDialog.open() }
            }

            Item { width: 1; height: 8 }
            // ── 2. Arbetsmapp ──
            Heading { no: "2"; title: qsTr("Workspace"); done: wsField.text.trim() !== "" }
            Desc { text: qsTr("The list of your addons and their version history (git) are kept here. The folder is created if it does not exist.") }
            Row {
                x: 32
                spacing: 8
                G.FlatField {
                    id: wsField
                    v2: true
                    v2Color: "#11161F"
                    width: col.width - 32 - wsBtn.width - 8
                    height: 38
                    fontSize: 14
                }
                Btn { id: wsBtn; soft: true; implicitHeight: 38; text: qsTr("Choose …"); onClicked: wsDialog.open() }
            }

            Item { width: 1; height: 8 }
            // ── 3. AI ──
            Heading { no: "3"; title: qsTr("AI"); done: sp.aiOk }
            Desc { text: qsTr("The chat in each addon runs on your own account with the AI you choose. Your code is sent to that service – nothing else, and the program stores no passwords. You can change it later.") }
            Row {
                x: 32
                spacing: 8
                AiCard { key: "claude" }
                AiCard { key: "codex" }
                AiCard { key: "gemini" }
                AiCard { key: "none" }
            }

            Item { width: 1; height: 8 }
            // ── 4. GitHub ──
            Heading { no: "4"; title: "GitHub"; done: sp.github ? sp.ghOk : sp.gitOk }
            Desc { text: qsTr("With GitHub each addon gets a private repo – a backup, and what is needed for uploading to CurseForge. Without GitHub the program saves the versions with git on this computer; GitHub can be connected later.") }
            Row {
                x: 32
                spacing: 8
                Btn { selected: sp.github; text: qsTr("Use GitHub"); onClicked: sp.github = true }
                Btn { selected: !sp.github; text: qsTr("Skip – only on this computer"); onClicked: sp.github = false }
            }
            ToolLine { visible: sp.github; tool: "gh"; label: "GitHub CLI (gh)" }
            ToolLine { visible: !sp.gitOk; tool: "git"; label: "git" }
            Desc {
                visible: !sp.first
                text: qsTr("The choice applies to new addons. Existing addons keep GitHub or the computer.")
            }
        }
    }

    buttons: [
        Btn { soft: true; implicitHeight: 36; enabledState: !sp.scanning; text: qsTr("Check again"); onClicked: sp.rescan() },
        Btn { soft: true; implicitHeight: 36; visible: !sp.first; text: qsTr("Cancel"); onClicked: sp.close() },
        Btn {
            primary: true
            implicitHeight: 36
            enabledState: sp.canFinish
            text: sp.first ? qsTr("Get started") : qsTr("Save")
            onClicked: {
                const wasFirst = sp.first;
                const r = JSON.parse(backend.setupFinish(sp.wow, wsField.text.trim(), sp.github, sp.aiPick));
                if (!r.ok) {
                    sp.statusText = r.error;
                    sp.statusColor = accent.errorBright;
                    return;
                }
                sp.close();
                sp.finished(sp.github, wasFirst);
            }
        }
    ]
}
