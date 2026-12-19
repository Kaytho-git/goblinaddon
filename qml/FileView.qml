// Editorn i fliken Filer (dec 2026): en fil ur FileList i Monaco (EditorView). Ändrad fil = diffvy mot senaste
// commit inuti filen, den nya sidan går att redigera. Spara = Ctrl+S eller knappen → backend.saveFile
// (gcpanel/editor.save: skriver bara om filen på disk är den som öppnades, annars frågar raden "ändrad utanför").
// Osparat: ← / Esc / stänga fönstret / öppna en annan fil frågar först (Spara / Släng / Fortsätt redigera).
// Felen på raderna: luacheck på texten som den står (även osparad) + Lua-felen från spelet (BugSack) i filen;
// "N problem" i rubriken hoppar till nästa (som F8). Högerklick → Förklara / Låt AI rätta / Fråga AI … (frågan
// skrivs i en rad ovanför koden) → backend.editorAsk → addonens chatt (askedAi: AddonPage byter till Chatt);
// osparat sparas först (AI:n läser filen på disk). "Öppna i <editor>" startar den valda editorn. Binära/stora filer visas inte, bara knappen.
import QtQuick
import "Goblin" as G

FocusScope {
    id: fv
    property string name: ""
    property string path: ""
    property var info: null            // editor.read, eller null medan den läses
    property string last: ""           // senaste svaret (oförändrat → vyn rörs inte)
    property string baseHash: ""       // filen på disk när den öppnades/sparades senast
    property bool used: false          // WebEngine startas först när en fil har visats (och behålls sedan)
    property bool saving: false
    property bool conflict: false      // filen har ändrats utanför sedan den öppnades
    property var leave: null           // det som väntar på svar om osparat: {what: "back"|"close"|"open"|"ai", name, path, ai}
    property var aiAsk: null
    property int nextLine: 0           // filen som öppnas härnäst visas på den raden (Ctrl+klick till en annan fil)
    property bool showBack: true       // "← Filer" (inte i Koda själv: fillistan står bredvid)           // "Fråga AI …": raderna (editorns d) medan frågan skrivs
    signal back()
    signal note(string text)
    signal closeWindow()               // fönstret får stängas nu (efter Spara/Släng)
    signal openOther(string name, string path)
    signal findAll(string text)        // Ctrl+Shift+F i editorn (markerat ord med)
    signal askedAi()                   // frågan skickad: visa chatten

    readonly property var choice: JSON.parse(backend.editorChoice)
    readonly property string editorName: choice.chosen ? (choice.chosen.name || qsTr("the system's choice")) : ""
    readonly property int cut: path.lastIndexOf("/") + 1
    readonly property bool narrow: width < 640   // Koda själv med chatten bredvid: kortare texter i rubriken
    readonly property bool canShow: !!info && !info.error
    readonly property bool dirty: !!loader.item && loader.item.dirty && canShow
    readonly property int errors: loader.item && canShow ? loader.item.errors : 0
    readonly property int problems: loader.item && canShow ? loader.item.errors + loader.item.warnings : 0

    function open(n, p) {
        name = n;
        path = p;
        info = null;
        last = "";
        conflict = false;
        leave = null;
        backend.readFile(n, p);
        forceActiveFocus();
    }
    // läget lästes om: läs filen igen, men inte medan något är osparat (det skulle skriva över det man skrivit)
    function reload() { if (path && !dirty && !saving) backend.readFile(name, path); }
    function discard() {
        if (loader.item) loader.item.dirty = false;   // nästa gaShow nollställer också i sidan
        last = "";
        conflict = false;
        backend.readFile(name, path);
    }
    function openExternal() {
        const err = backend.openFile(name, path, 1);
        if (err === "none")
            note(qsTr("No editor found. Install one, e.g. VS Code or Kate."));
        else if (err)
            note(qsTr("Could not open the editor: %1").arg(err));
    }
    function save(force) {
        if (!loader.item || !canShow || saving || (!dirty && !force))
            return;
        saving = true;
        loader.item.getSaveText(text => {
            if (text === null || text === undefined) {
                saving = false;
                return;
            }
            backend.saveFile(name, path, text, baseHash, info.encoding || "utf-8", !!force);
        });
    }
    // något vill lämna filen: fråga om något är osparat, annars gör det direkt
    function request(what, n, p, line) {
        if (!dirty) {
            finish({ "what": what, "name": n, "path": p, "line": line || 0 });
            return;
        }
        leave = { "what": what, "name": n || "", "path": p || "", "line": line || 0 };
    }
    // Ctrl+klick på addonens egen kod: samma fil = till raden, annars den filen (osparat frågar först)
    function goTo(p, line) {
        if (p === path) {
            if (loader.item) loader.item.reveal(line);
        } else {
            request("open", name, p, line);
        }
    }
    // AI i editorn: "ask" väntar på frågan; osparat sparas först (AI:n läser filen på disk)
    function ai(d) {
        if (d.kind === "ask" && !d.question) {
            aiAsk = d;
            Qt.callLater(() => aiField.field.forceActiveFocus());
            return;
        }
        aiAsk = null;
        if (dirty)
            leave = { "what": "ai", "ai": d };
        else
            sendAi(d);
    }
    function sendAi(d) {
        const err = backend.editorAsk(name, path, JSON.stringify(d));
        if (err === "running")
            note(qsTr("%1 is already working in %2 – wait until it is done.").arg(backend.aiName).arg(name));
        else if (err)
            note(err);
        else
            askedAi();
    }
    function finish(l) {
        leave = null;
        if (!l)
            return;
        if (l.what === "ai")
            sendAi(l.ai);
        else if (l.what === "back")
            back();
        else if (l.what === "close")
            closeWindow();
        else if (l.what === "open") {
            nextLine = l.line || 0;
            openOther(l.name, l.path);
        }
    }

    Connections {
        target: backend
        function onProblemsReady(n, p, version, json) {
            if (n === fv.name && p === fv.path && loader.item)
                loader.item.marks(json, version);
        }
        function onSymbolsReady(n, p, json) {
            if (n === fv.name && p === fv.path && loader.item)
                loader.item.symbols(json);
        }
        function onBugsChanged() { if (loader.item && fv.canShow) loader.item.lintAgain(); }
        function onFileReady(n, p, json) {
            if (n !== fv.name || p !== fv.path)
                return;
            if (fv.info && json === fv.last)   // omläst men oförändrad: rör inte vyn (rullningen ligger kvar)
                return;
            if (fv.dirty)                      // kom medan man skrev: släpp det (sparat/slängt läses om sedan)
                return;
            fv.last = json;
            const d = JSON.parse(json);
            if (fv.nextLine) {
                d.line = fv.nextLine;
                fv.nextLine = 0;
            }
            fv.info = d;
            fv.baseHash = fv.info.hash || "";
            if (fv.canShow) {
                fv.used = true;
                if (loader.item) loader.item.show(fv.info);
            }
        }
        function onFileSaved(n, p, json) {
            if (n !== fv.name || p !== fv.path)
                return;
            fv.saving = false;
            const d = JSON.parse(json);
            if (d.ok) {
                fv.baseHash = d.hash;
                fv.conflict = false;
                if (loader.item) loader.item.markSaved();
                fv.note(qsTr("Saved %1.").arg(fv.path));
                backend.refresh_one(fv.name);   // läget (ändrad/ej pushad) och diffvyn läses om
                const l = fv.leave;
                if (l) fv.finish(l);
            } else if (d.error === "conflict") {
                fv.conflict = true;
            } else
                fv.note(qsTr("Could not save %1: %2").arg(fv.path).arg(d.error));
        }
    }
    Keys.onEscapePressed: fv.request("back")

    // ── rubriken: ← Filer, sökvägen, läget, Spara, Öppna i … ──
    Item {
        id: head
        anchors { top: parent.top; left: parent.left; right: parent.right }
        height: 44
        Btn {
            id: backBtn
            visible: fv.showBack
            width: visible ? implicitWidth : 0
            anchors { left: parent.left; leftMargin: fv.showBack ? -8 : 0; verticalCenter: parent.verticalCenter }
            text: "← " + qsTr("Files")
            onClicked: fv.request("back")
        }
        Text {
            id: dirT
            anchors { left: backBtn.right; leftMargin: fv.showBack ? 10 : 0; verticalCenter: parent.verticalCenter }
            text: fv.path.slice(0, fv.cut)
            color: "#566173"
            font.family: "IBM Plex Mono"
            font.pixelSize: G.Type.small
        }
        Text {
            id: nameT
            anchors { left: dirT.right; verticalCenter: parent.verticalCenter }
            width: Math.min(implicitWidth, probT.x - x - 14)
            elide: Text.ElideRight
            text: fv.path.slice(fv.cut)
            color: "#E6ECF5"
            font.family: "IBM Plex Mono"
            font.pixelSize: G.Type.small
        }
        Text {
            id: probT
            anchors { right: stateT.left; rightMargin: stateT.text ? 14 : 0; verticalCenter: parent.verticalCenter }
            text: fv.problems === 1 ? qsTr("1 problem") : fv.problems > 1 ? qsTr("%1 problems").arg(fv.problems) : ""
            color: fv.errors ? accent.errorBright : "#E3A64B"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.meta + 1
            font.underline: probMouse.containsMouse
            MouseArea {
                id: probMouse
                visible: fv.problems > 0
                anchors.fill: parent
                anchors.margins: -4
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: if (loader.item) loader.item.nextProblem()
            }
        }
        Text {
            id: stateT
            anchors { right: findBtn.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            // smal editor: bara ● för osparat (diffvyn visar själv att filen är ändrad sedan commit)
            text: fv.saving ? qsTr("Saving …")
                  : fv.dirty ? (fv.narrow ? "●" : "● " + qsTr("Not saved"))
                  : fv.narrow ? ""
                  : fv.info && fv.info.original !== null && fv.info.original !== undefined ? qsTr("Changed since the last commit")
                  : ""
            color: fv.dirty ? accent.text : "#6FA8F0"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.meta + 1
        }
        Btn {   // sök (och ersätt) i filen: Monacos sökruta, samma som Ctrl+F / Ctrl+H
            id: findBtn
            anchors { right: saveBtn.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
            visible: fv.canShow
            width: visible ? implicitWidth : 0
            text: qsTr("Find")
            onClicked: if (loader.item) loader.item.find()
        }
        Btn {
            id: saveBtn
            anchors { right: openBtn.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            visible: fv.canShow
            primary: fv.dirty
            soft: !fv.dirty
            enabledState: fv.dirty && !fv.saving
            text: qsTr("Save")
            onClicked: fv.save(false)
        }
        Btn {
            id: openBtn
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            soft: true
            enabledState: !!fv.choice.chosen
            // smal editor (Koda själv med chatten): bara editorns namn
            text: !fv.choice.chosen ? qsTr("No editor found") : fv.narrow ? "↗ " + fv.editorName : qsTr("Open in %1").arg(fv.editorName)
            onClicked: fv.openExternal()
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#161D29" }
    }

    // ── frågan: osparat på väg bort, eller filen ändrad utanför ──
    Rectangle {
        id: ask
        visible: fv.conflict || !!fv.leave
        anchors { top: head.bottom; topMargin: 8; left: parent.left; right: parent.right }
        height: visible ? 48 : 0
        radius: 6
        color: "#121925"
        border.width: 1
        border.color: "#1F2836"
        Text {
            anchors { left: parent.left; leftMargin: 14; right: askBtns.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: fv.conflict ? qsTr("%1 has been changed elsewhere since you opened it.").arg(fv.path.slice(fv.cut))
                  : fv.leave && fv.leave.what === "ai" ? qsTr("Save first, so that %1 sees what you have written.").arg(backend.aiName)
                  : qsTr("You have unsaved changes in %1.").arg(fv.path.slice(fv.cut))
            color: "#E6ECF5"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        Row {
            id: askBtns
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            spacing: 6
            Btn {
                primary: true
                enabledState: !fv.saving
                text: fv.conflict ? qsTr("Save anyway") : fv.leave && fv.leave.what === "ai" ? qsTr("Save and ask") : qsTr("Save")
                onClicked: fv.save(fv.conflict)
            }
            Btn {
                soft: true
                visible: !(fv.leave && fv.leave.what === "ai" && !fv.conflict)
                text: fv.conflict ? qsTr("Read it again") : qsTr("Throw away")
                onClicked: {
                    const l = fv.leave;
                    fv.discard();
                    if (l) fv.finish(l);
                }
            }
            Btn {
                text: qsTr("Keep editing")
                onClicked: { fv.leave = null; fv.conflict = false; if (loader.item) loader.item.focusEditor(); }
            }
        }
    }

    // ── "Fråga AI …": frågan om de markerade raderna ──
    Rectangle {
        id: aiRow
        visible: !!fv.aiAsk
        anchors { top: ask.visible ? ask.bottom : head.bottom; topMargin: 8; left: parent.left; right: parent.right }
        height: visible ? 48 : 0
        radius: 6
        color: "#121925"
        border.width: 1
        border.color: "#1F2836"
        Keys.onEscapePressed: { fv.aiAsk = null; if (loader.item) loader.item.focusEditor(); }
        Text {
            id: aiWhere
            anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
            text: !fv.aiAsk ? "" : fv.aiAsk.from === fv.aiAsk.to ? qsTr("Ask %1 about line %2:").arg(backend.aiName).arg(fv.aiAsk.from)
                  : qsTr("Ask %1 about lines %2–%3:").arg(backend.aiName).arg(fv.aiAsk.from).arg(fv.aiAsk.to)
            color: "#9AA6B8"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        G.FlatField {
            id: aiField
            anchors { left: aiWhere.right; leftMargin: 10; right: aiBtns.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            v2: true
            v2Color: "#0D121A"
            height: 34
            fontSize: G.Type.small
            hint: qsTr("Your question …  (Enter sends, Esc closes)")
            onAccepted: aiSend.clicked()
        }
        Row {
            id: aiBtns
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            spacing: 6
            Btn {
                id: aiSend
                primary: true
                enabledState: aiField.text.trim() !== ""
                text: qsTr("Ask")
                onClicked: {
                    if (!fv.aiAsk || aiField.text.trim() === "")
                        return;
                    const d = Object.assign({}, fv.aiAsk, { "question": aiField.text.trim() });
                    aiField.text = "";
                    fv.ai(d);
                }
            }
            Btn {
                text: qsTr("Cancel")
                onClicked: { fv.aiAsk = null; if (loader.item) loader.item.focusEditor(); }
            }
        }
    }

    // ── filen ──
    Loader {
        id: loader
        anchors { top: aiRow.visible ? aiRow.bottom : ask.visible ? ask.bottom : head.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
        active: fv.used
        visible: fv.canShow
        source: "EditorView.qml"
        onLoaded: if (fv.canShow) item.show(fv.info)
    }
    Connections {
        target: loader.item
        ignoreUnknownSignals: true
        function onSaveRequested() { fv.save(false); }
        function onLintRequested(text, version) { backend.lintFile(fv.name, fv.path, text, version); }
        function onAiRequested(d) { fv.ai(d); }
        function onGotoRequested(p, line) { fv.goTo(p, line); }
        function onFindAllRequested(text) { fv.findAll(text); }
    }
    Text {
        anchors { top: head.bottom; topMargin: 18; left: parent.left; right: parent.right }
        visible: !fv.canShow
        wrapMode: Text.WordWrap
        text: !fv.info ? qsTr("Reading …")
              : fv.info.error === "binary" ? qsTr("This file is not text (an image, a sound …) and is not shown here.")
              : fv.info.error === "large" ? qsTr("The file is too large to show here.")
              : fv.info.error === "missing" ? qsTr("The file does not exist.")
              : qsTr("Could not read the file: %1").arg(fv.info.error)
        color: "#7D899C"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.small
    }
}
