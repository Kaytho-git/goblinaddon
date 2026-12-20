// Settings: the program, the language, the editor (gcpanel/editor.py) and the accent colour (gcpanel/look.py → state/settings.json):
// colour swatches (the class colours, Shaman by default). Applies at once. (Style and glass were removed Dec 2026.)
import QtQuick
import QtQuick.Dialogs
import "Goblin" as G

Pop {
    id: set
    property var c: ({ "accents": [] })
    property string hovered: ""
    property var setupS: ({})
    signal openSetup()
    signal openImport()
    signal openUpdate()
    signal openPlan(string kind)
    property var helperS: ({})
    title: qsTr("Settings")
    sub: qsTr("The program, the language, the editor and the look. Everything but the program changes at once.")
    boxW: 760
    boxH: 640
    property string pendingEditor: ""   // the program chosen with "Add your own …", waiting for Add/Cancel
    property string editorError: ""
    function chosenEditor(id) { const e = JSON.parse(backend.editorChoice).chosen; return !!e && e.id === id; }
    function reload() { c = JSON.parse(backend.lookChoice); setupS = JSON.parse(backend.setupState); helperS = JSON.parse(backend.helperState()); }
    function show() { reload(); hovered = ""; pendingEditor = ""; editorError = ""; open(); }
    function programName(url) {   // "file:///…/Sublime%20Text.exe" → "Sublime Text"
        const last = decodeURIComponent(url.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "");
        return last.replace(/\.(exe|app|AppImage)$/i, "") || last;
    }
    function addEditor() {
        const r = JSON.parse(backend.addEditor(pendingEditor));
        editorError = r.ok ? "" : r.error;
        pendingEditor = "";
    }
    FileDialog {
        id: editorDialog
        title: qsTr("Choose the editor program")
        fileMode: FileDialog.OpenFile
        onAccepted: { set.editorError = ""; set.pendingEditor = selectedFile.toString(); }
    }
    Connections { target: backend; function onLookChanged() { set.reload(); } }

    readonly property var swatches: c.accents
    readonly property var chosenAccent: swatches.find(a => a.id === c.accent) || ({ "name": "?" })
    component Heading: Column {
        property string title
        property string desc
        width: parent.width
        spacing: 4
        Text {
            text: parent.title
            color: "#E6ECF5"
            font.family: "IBM Plex Sans"
            font.weight: Font.DemiBold
            font.pixelSize: G.Type.body
        }
        Text {
            width: parent.width
            visible: text !== ""
            text: parent.desc
            wrapMode: Text.WordWrap
            color: "#8B98AD"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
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
            width: flick.width
            spacing: 26

            // ── The program (setup.py): shown here, changed in the guide ──
            Column {
                width: parent.width
                spacing: 8
                Heading { title: qsTr("The program"); desc: qsTr("Where WoW and your addons are, and whether GitHub is used.") }
                Repeater {
                    model: [["WoW", set.setupS.wowRoot || "–"], [qsTr("Workspace"), set.setupS.workspace || "–"],
                            ["AI", set.setupS.ai === "none" ? qsTr("Without AI") : backend.aiName],
                            ["GitHub", set.setupS.github === "local" ? qsTr("No – only on this computer")
                                     : set.setupS.githubUser ? qsTr("Yes – %1").arg(set.setupS.githubUser) : qsTr("Yes")]]
                    Row {
                        required property var modelData
                        width: col.width
                        spacing: 12
                        Text {
                            width: 100
                            text: parent.modelData[0]
                            color: "#8B98AD"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                        Text {
                            width: parent.width - 112
                            elide: Text.ElideMiddle
                            text: parent.modelData[1]
                            color: "#D9E0EA"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                    }
                }
                Row {
                    spacing: 8
                    Btn { soft: true; text: qsTr("Change …"); onClicked: set.openSetup() }
                    Btn { visible: backend.useGithub; soft: true; text: qsTr("Fetch my addons from GitHub …"); onClicked: set.openImport() }
                }
            }

            // ── Language (gcpanel/i18n.py) ──
            Column {
                width: parent.width
                spacing: 10
                Heading { title: qsTr("Language") }
                LangPicker {}
            }

            // ── The editor ("Open in …" in the Files tab, gcpanel/editor.py) ──
            Column {
                width: parent.width
                spacing: 10
                id: edCol
                readonly property var ed: JSON.parse(backend.editorChoice)
                readonly property var chosen: ed.chosen
                Heading {
                    title: qsTr("Editor")
                    desc: !edCol.ed.editors.length ? qsTr("No editor found. Install one, e.g. VS Code or Kate.")
                          : edCol.chosen && !edCol.chosen.line ? qsTr("Opens a file from the Files tab – at the top, not at the right line.")
                          : qsTr("Opens a file from the Files tab, at the right line.")
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    Repeater {
                        model: edCol.ed.editors
                        Btn {
                            required property var modelData
                            text: modelData.name || qsTr("The system's choice")
                            selected: set.chosenEditor(modelData.id)
                            onClicked: backend.setEditor(modelData.id)
                        }
                    }
                    Btn {
                        soft: true
                        text: qsTr("Add your own …")
                        visible: !set.pendingEditor
                        onClicked: editorDialog.open()
                    }
                    Btn {
                        soft: true
                        visible: !!edCol.chosen && edCol.chosen.custom && !set.pendingEditor
                        text: visible ? qsTr("Remove %1").arg(edCol.chosen.name) : ""
                        onClicked: backend.removeEditor(edCol.chosen.id)
                    }
                }
                // a custom editor can only open the file – say so before it is added
                Column {
                    visible: !!set.pendingEditor
                    width: parent.width
                    spacing: 8
                    Text {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        text: qsTr("%1 opens the file, but cannot jump to the right line (for example when you click an error) – only the editors GoblinAddon knows can: VS Code, VSCodium, Kate, Text Editor and gedit.")
                              .arg(set.programName(set.pendingEditor))
                        color: "#E5A50A"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.small
                    }
                    Row {
                        spacing: 6
                        Btn { primary: true; text: qsTr("Add %1").arg(set.programName(set.pendingEditor)); onClicked: set.addEditor() }
                        Btn { text: qsTr("Cancel"); onClicked: set.pendingEditor = "" }
                    }
                }
                Text {
                    visible: !!set.editorError
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: set.editorError
                    color: accent.errorBright
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
            }

            // ── GoblinAddon itself: the version and the update (gcpanel/update.py) ──
            Column {
                id: updCol
                readonly property var u: JSON.parse(backend.updateInfo)
                width: parent.width
                spacing: 10
                Heading {
                    title: qsTr("Version")
                    desc: (updCol.u.current ? qsTr("GoblinAddon %1.").arg(updCol.u.current) + " " : "")
                          + (updCol.u.checking ? qsTr("Checking for updates …")
                             : updCol.u.available ? qsTr("An update is available.")
                             : updCol.u.error ? updCol.u.error
                             : updCol.u.kind ? qsTr("Up to date.") : "")
                }
                Row {
                    spacing: 8
                    Btn {
                        visible: updCol.u.available === true
                        primary: true
                        text: qsTr("See what is new …")
                        onClicked: set.openUpdate()
                    }
                    Btn {
                        soft: true
                        enabledState: !updCol.u.checking
                        text: qsTr("Check for updates")
                        onClicked: backend.checkUpdate()
                    }
                    Btn {   // the GitHub template with version and system filled in (update.report_url)
                        text: qsTr("Report a problem …")
                        onClicked: backend.reportProblem(updCol.u.current || "")
                    }
                }
            }

            // ── The AI: skills (gcpanel/aiskills.py) and when New chat lights up (the meter by the input) ──
            Column {
                id: skCol
                width: parent.width
                spacing: 10
                property var st: ({ "builtin": [], "own": [], "builtinOn": true })
                property string err: ""
                function reload() { st = JSON.parse(backend.skillsState()); }
                Connections { target: backend; function onSkillsChanged() { skCol.reload(); } }
                Component.onCompleted: reload()
                Connections { target: set; function onVisibleChanged() { if (set.visible) skCol.reload(); } }
                Heading {
                    title: qsTr("Skills for the AI")
                    desc: qsTr("Short guides the AI reads only when a task fits – only their names and descriptions go with each message. Add your own: a folder with a SKILL.md in your skills folder; the same name as one of GoblinAddon's replaces it. They are used with every AI and stay when GoblinAddon is updated.")
                }
                Column {
                    width: parent.width
                    spacing: 4
                    Repeater {
                        model: skCol.st.builtin.concat(skCol.st.own.map(o => Object.assign({ "own": true }, o)))
                        Text {
                            required property var modelData
                            width: parent.width
                            elide: Text.ElideRight
                            textFormat: Text.StyledText
                            readonly property bool off: !modelData.own && (!skCol.st.builtinOn || modelData.replaced)
                            text: "<b>" + modelData.name + "</b>  "
                                  + (modelData.own ? (modelData.ok ? qsTr("yours") : qsTr("yours – needs a name and a description at the top"))
                                     : modelData.replaced ? qsTr("replaced by yours") : !skCol.st.builtinOn ? qsTr("off") : "GoblinAddon")
                            color: modelData.own && !modelData.ok ? accent.errorBright : off ? "#566173" : "#C9D2DE"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                    }
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    Btn {
                        text: skCol.st.builtinOn ? qsTr("GoblinAddon's skills: on") : qsTr("GoblinAddon's skills: off")
                        selected: skCol.st.builtinOn
                        onClicked: backend.setSkillsBuiltin(!skCol.st.builtinOn)
                    }
                    Btn { soft: true; text: qsTr("Open your skills folder"); onClicked: backend.openSkillsFolder() }
                    G.FlatField {
                        id: skName
                        width: 200
                        height: 34
                        hint: qsTr("name of a new skill")
                        onAccepted: newSkillBtn.clicked()
                    }
                    Btn {
                        id: newSkillBtn
                        soft: true
                        enabledState: skName.text.trim() !== ""
                        text: qsTr("New skill")
                        onClicked: { skCol.err = backend.newSkill(skName.text); if (!skCol.err) skName.text = ""; }
                    }
                }
                Text {
                    visible: skCol.err !== ""
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: skCol.err
                    color: accent.errorBright
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Item { width: 1; height: 8 }
                Heading {
                    title: qsTr("New chat reminder")
                    desc: qsTr("New chat by the input lights up when the chat's context is this full. A new chat per task keeps every message cheaper.")
                }
                Row {
                    spacing: 6
                    Repeater {
                        model: [50, 60, 70, 80, 90]
                        Btn {
                            required property int modelData
                            text: modelData + " %"
                            selected: backend.newChatAt === modelData
                            onClicked: backend.setNewChatAt(modelData)
                        }
                    }
                }
            }

            // ── The helper addon in AddOns (gcpanel/helper.py): Lua errors from the game without BugSack ──
            Column {
                width: parent.width
                spacing: 10
                visible: set.helperS.status !== undefined && set.helperS.status !== "nowow"
                Heading {
                    title: qsTr("Lua errors from the game")
                    desc: (set.helperS.status === "current" ? qsTr("The GoblinAddon helper %1 is installed.").arg(set.helperS.version || "") + " " + qsTr("It catches the game's Lua errors and writes a line in the chat when one happens; GoblinAddon shows them after /reload. Your addons can also write to a debug log with GoblinAddon_Log(...).")
                           : set.helperS.status === "outdated" ? qsTr("The GoblinAddon helper %1 is installed; %2 is available.").arg(set.helperS.version || "?").arg(set.helperS.latest || "?")
                           : qsTr("Optional: a small helper addon catches the game's Lua errors and writes a line in the chat when one happens (not needed if you have BugSack), and gives your addons a debug log, GoblinAddon_Log(...). GoblinAddon shows both after /reload. Nothing is installed unless you choose to."))
                          + (set.helperS.buggrabber ? " " + qsTr("BugSack is installed – GoblinAddon already reads its errors.") : "")
                }
                Row {
                    spacing: 8
                    Btn {
                        visible: set.helperS.status !== "current"
                        primary: set.helperS.status === "outdated" || !set.helperS.buggrabber
                        soft: !primary
                        text: set.helperS.status === "outdated" ? qsTr("Update the helper …") : qsTr("Install the helper …")
                        onClicked: set.openPlan("helper")
                    }
                    Btn {
                        visible: set.helperS.status === "current" || set.helperS.status === "outdated"
                        text: qsTr("Remove …")
                        onClicked: set.openPlan("helperremove")
                    }
                }
            }

            // ── lupa missing (only from source, proc.lupa_hint): the command that installs it ──
            Column {
                id: luaCol
                readonly property var hint: JSON.parse(backend.luaHint)
                visible: !!hint.command
                width: parent.width
                spacing: 10
                Heading {
                    title: qsTr("Error check (luacheck)")
                    desc: luaCol.hint.fallback
                          ? qsTr("The built-in error check needs the Python package lupa. Until it is installed, the luacheck on your computer is used. Run this once, then restart GoblinAddon:")
                          : qsTr("The code is not checked for errors: the Python package lupa is missing. Run this once, then restart GoblinAddon:")
                }
                Row {
                    spacing: 8
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: luaCol.hint.command || ""
                        color: luaCol.hint.fallback ? "#D9E0EA" : "#E5A50A"
                        font.family: "IBM Plex Mono"
                        font.pixelSize: G.Type.small
                    }
                    Btn {
                        soft: true
                        text: qsTr("Copy")
                        onClicked: backend.copyText(luaCol.hint.command)
                    }
                }
            }

            // ── WoW's API in the editor (gcpanel/wowapi.py): when it was fetched, Fetch now ──
            Column {
                width: parent.width
                spacing: 10
                readonly property var api: JSON.parse(backend.wowapiState)
                Heading {
                    title: qsTr("WoW's API in the editor")
                    desc: parent.api.running ? qsTr("Fetching … (about half a minute)")
                          : parent.api.error ? qsTr("Could not fetch: %1").arg(parent.api.error)
                          : parent.api.fetched ? qsTr("Suggestions and help for the game's functions and events. Fetched %1 – again every week and after a patch.")
                                                 .arg(new Date(parent.api.fetched * 1000).toLocaleDateString(Qt.locale(), "yyyy-MM-dd"))
                          : qsTr("Not fetched yet.")
                }
                Btn {
                    soft: true
                    enabledState: !parent.api.running
                    text: qsTr("Fetch now")
                    onClicked: backend.wowapiRefresh()
                }
            }

            // ── Colour ──
            Column {
                width: parent.width
                spacing: 12
                Heading { title: qsTr("Colour"); desc: qsTr("Buttons, highlights, accent lines and rings.") }
                Flow {
                    width: parent.width
                    spacing: 10
                    Repeater {
                        model: set.swatches
                        Rectangle {
                            id: sw
                            required property var modelData
                            readonly property bool chosen: modelData.id === set.c.accent
                            width: 40
                            height: 40
                            color: "transparent"
                            border.width: chosen ? 2 : (swArea.containsMouse ? 1 : 0)
                            border.color: chosen ? "#E6ECF5" : "#8B98AD"
                            antialiasing: true
                            Rectangle {
                                anchors { fill: parent; margins: 4 }
                                color: sw.modelData.color
                                Canvas {
                                    anchors.fill: parent
                                    visible: sw.chosen
                                    property color mark: sw.modelData.on
                                    onMarkChanged: requestPaint()
                                    onPaint: {
                                        const ctx = getContext("2d");
                                        ctx.reset();
                                        ctx.strokeStyle = mark;
                                        ctx.lineWidth = 2.5;
                                        ctx.beginPath();
                                        ctx.moveTo(width / 2 - 7, height / 2);
                                        ctx.lineTo(width / 2 - 2.5, height / 2 + 4.5);
                                        ctx.lineTo(width / 2 + 6.5, height / 2 - 5);
                                        ctx.stroke();
                                    }
                                }
                            }
                            MouseArea {
                                id: swArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onContainsMouseChanged: set.hovered = containsMouse ? sw.modelData.name : ""
                                onClicked: if (!sw.chosen) backend.setLook("accent", sw.modelData.id)
                            }
                        }
                    }
                }
                Text {
                    text: set.hovered !== "" ? set.hovered : qsTr("Chosen: %1").arg(set.chosenAccent.name)
                    color: set.hovered !== "" ? "#E6ECF5" : "#8B98AD"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
            }
        }
    }
    buttons: [ Btn { soft: true; implicitHeight: 36; text: qsTr("Close"); onClicked: set.close() } ]
}
