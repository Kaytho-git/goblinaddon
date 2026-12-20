// The editor in the Files tab (Dec 2026): a file from FileList in Monaco (EditorView). Changed file = diff view against the latest
// commit inside the file, the new side can be edited. Save = Ctrl+S or the button → backend.saveFile
// (gcpanel/editor.save: writes only if the file on disk is the one that was opened, otherwise the line "changed outside" asks).
// Unsaved: ← / Esc / closing the window / opening another file asks first (Save / Throw away / Keep editing).
// The errors on the lines: luacheck on the text as it stands (even unsaved) + the Lua errors from the game (BugSack) in the file;
// "N problems" in the heading jumps to the next (like F8). Right-click → Explain / Let AI fix / Ask AI … (the question
// is typed in a line above the code) → backend.editorAsk → the addon's chat (askedAi: AddonPage switches to Chat);
// unsaved is saved first (the AI reads the file on disk). "Open in <editor>" starts the chosen editor. Binary/large files are not shown, only the button.
import QtQuick
import "Goblin" as G

FocusScope {
    id: fv
    property string name: ""
    property string path: ""
    property var info: null            // editor.read, or null while it is being read
    property string last: ""           // the latest answer (unchanged → the view is not touched)
    property string baseHash: ""       // the file on disk when it was last opened/saved
    property bool used: false          // WebEngine starts only once a file has been shown (and is then kept)
    property bool saving: false
    property bool conflict: false      // the file has been changed outside since it was opened
    property var leave: null           // what waits for an answer about unsaved: {what: "back"|"close"|"open"|"ai", name, path, ai}
    property var aiAsk: null
    property int nextLine: 0           // the file opened next is shown at that line (Ctrl+click to another file)
    property bool showBack: true       // "← Files" (not in Code yourself: the file list is beside it)           // "Ask AI …": the lines (the editor's d) while the question is typed
    signal back()
    signal note(string text)
    signal closeWindow()               // the window may close now (after Save/Throw away)
    signal openOther(string name, string path)
    signal findAll(string text)        // Ctrl+Shift+F in the editor (with the selected word)
    signal askedAi()                   // the question sent: show the chat

    readonly property var choice: JSON.parse(backend.editorChoice)
    readonly property string editorName: choice.chosen ? (choice.chosen.name || qsTr("the system's choice")) : ""
    readonly property int cut: path.lastIndexOf("/") + 1
    readonly property bool narrow: width < 640   // Code yourself with the chat beside: shorter texts in the heading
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
    // the state was reread: read the file again, but not while something is unsaved (it would overwrite what you wrote)
    function reload() { if (path && !dirty && !saving) backend.readFile(name, path); }
    function discard() {
        if (loader.item) loader.item.dirty = false;   // the next gaShow also resets in the page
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
    // something wants to leave the file: ask if something is unsaved, otherwise do it at once
    function request(what, n, p, line) {
        if (!dirty) {
            finish({ "what": what, "name": n, "path": p, "line": line || 0 });
            return;
        }
        leave = { "what": what, "name": n || "", "path": p || "", "line": line || 0 };
    }
    // Ctrl+click on the addon's own code: same file = to the line, otherwise that file (unsaved asks first)
    function goTo(p, line) {
        if (p === path) {
            if (loader.item) loader.item.reveal(line);
        } else {
            request("open", name, p, line);
        }
    }
    // AI in the editor: "ask" waits for the question; unsaved is saved first (the AI reads the file on disk)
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
            if (fv.info && json === fv.last)   // reread but unchanged: do not touch the view (the scroll stays)
                return;
            if (fv.dirty)                      // came while typing: drop it (saved/thrown away is reread afterwards)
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
                backend.refresh_one(fv.name);   // the state (changed/not pushed) and the diff view are reread
                const l = fv.leave;
                if (l) fv.finish(l);
            } else if (d.error === "conflict") {
                fv.conflict = true;
            } else
                fv.note(qsTr("Could not save %1: %2").arg(fv.path).arg(d.error));
        }
    }
    Keys.onEscapePressed: fv.request("back")

    // ── the heading: ← Files, the path, the state, Save, Open in … ──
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
            // narrow editor: only ● for unsaved (the diff view shows by itself that the file has changed since commit)
            text: fv.saving ? qsTr("Saving …")
                  : fv.dirty ? (fv.narrow ? "●" : "● " + qsTr("Not saved"))
                  : fv.narrow ? ""
                  : fv.info && fv.info.original !== null && fv.info.original !== undefined ? qsTr("Changed since the last commit")
                  : ""
            color: fv.dirty ? accent.text : "#6FA8F0"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.meta + 1
        }
        Btn {   // search (and replace) in the file: Monaco's search box, same as Ctrl+F / Ctrl+H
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
            // narrow editor (Code yourself with the chat): only the editor's name
            text: !fv.choice.chosen ? qsTr("No editor found") : fv.narrow ? "↗ " + fv.editorName : qsTr("Open in %1").arg(fv.editorName)
            onClicked: fv.openExternal()
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#161D29" }
    }

    // ── the question: unsaved on its way out, or the file changed outside ──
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

    // ── "Ask AI …": the question about the selected lines ──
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

    // ── the file ──
    // The web view is drawn as an image: under the window's zoom (Goblin/Zoom.qml scales the whole layer, 94–104 %) or
    // at a fractional position Qt resamples that image, and letters lose pixel rows/columns (white text gets a coloured
    // fringe). So the view undoes the zoom (scale 1/zoom, on whole screen pixels) and the page zooms itself instead
    // (zoomFactor) – the same size, but the text is rendered sharp by the browser.
    Item {
        id: edBox
        anchors { top: aiRow.visible ? aiRow.bottom : ask.visible ? ask.bottom : head.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
        function snap() {
            if (edBox.width <= 0 || edBox.height <= 0) return;
            var p = edBox.mapToItem(null, 0, 0), q = edBox.mapToItem(null, edBox.width, edBox.height);
            var z = (q.x - p.x) / edBox.width;                     // the zoom down to screen pixels
            var x0 = Math.ceil(p.x - 0.001), y0 = Math.ceil(p.y - 0.001);
            var x1 = Math.floor(q.x + 0.001), y1 = Math.floor(q.y + 0.001);
            loader.scale = 1 / z;
            loader.x = (x0 - p.x) / z;
            loader.y = (y0 - p.y) / z;
            loader.width = Math.max(0, x1 - x0);                   // in screen pixels (the loader's scale cancels the zoom)
            loader.height = Math.max(0, y1 - y0);
            if (loader.item && Math.abs(loader.item.zoomFactor - z) > 0.001) loader.item.zoomFactor = z;
        }
        onXChanged: snap()
        onYChanged: snap()
        onWidthChanged: snap()
        onHeightChanged: snap()
        Component.onCompleted: snap()
        // the box also moves when something further out changes (panes, the window, animations) without a signal here:
        // check again now and then while the editor shows (cheap; unchanged values change nothing)
        Timer { interval: 300; repeat: true; running: loader.visible && loader.status === Loader.Ready; onTriggered: edBox.snap() }
        Loader {
            id: loader
            transformOrigin: Item.TopLeft
            active: fv.used
            visible: fv.canShow
            source: "EditorView.qml"
            onLoaded: { edBox.snap(); if (fv.canShow) item.show(fv.info); }
        }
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
