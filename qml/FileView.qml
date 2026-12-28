// The editor in the Files tab (Dec 2026): a file from FileList in Monaco (EditorView). Changed file = diff view against the latest
// commit inside the file, the new side can be edited. Save = Ctrl+S or the button → backend.saveFile
// (gcpanel/editor.save: writes only if the file on disk is the one that was opened, otherwise the line "changed outside" asks).
// Tabs (tabs, TabStrip.qml, shown when the addon has more than one file open): every file keeps its unsaved text, Ctrl+Z,
// cursor and scroll in the page (editor/index.html TABS), so going to another file or back to the list never asks. Asked first:
// closing a tab with something unsaved, closing the window (all unsaved files at once), Ask AI and Rename (they use the files
// on disk). At most MAX_TABS per addon: then the one not used for the longest, with nothing unsaved, is closed.
// Shift+F12 → usesAsked (the hits in the file list), F2 → the row above the code → renameAsked (PlanPop, gcpanel/luarefs.py).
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
    // the open files, all addons: [{name, path, info, last, hash, conflict, used}] – info … conflict of the shown one are the
    // properties here (put() keeps both the same)
    property var tabs: []
    property var unsaved: ({})         // {key: true}: the files with something unsaved (from the page)
    property var savingNow: ({})       // {key: true}: being written
    property string forced: ""         // the file read again after "Throw away": the text in the page is replaced
    property bool wantFocus: false     // the cursor into the code when the file is shown (a tab or Go to file)
    property int uses: 0
    readonly property int maxTabs: 12
    readonly property string key: name + "|" + path
    readonly property var here: tabs.filter(t => t.name === name)
    property string last: ""           // the latest answer (unchanged → the view is not touched)
    property string baseHash: ""       // the file on disk when it was last opened/saved
    property bool used: false          // WebEngine starts only once a file has been shown (and is then kept)
    readonly property bool saving: !!savingNow[key]
    property bool conflict: false      // the file has been changed outside since it was opened
    property var leave: null           // what waits for an answer about unsaved: {what: "close"|"closetab"|"ai"|"rename", d}
    property var aiAsk: null           // "Ask AI …": the lines (the editor's d) while the question is typed
    property var renAsk: null          // Rename: {line, col, word} while the new name is typed
    property int nextLine: 0           // the file opened next is shown at that line (Ctrl+click to another file)
    property bool showBack: true       // "← Files" (not in Code yourself: the file list is beside it)
    signal back()
    signal note(string text)
    signal closeWindow()               // the window may close now (after Save/Throw away)
    signal emptied()                   // the last tab was closed
    signal showUnsaved(string name, string path)   // a question about this file: show it (maybe another addon)
    signal keyPressed(string what)     // Ctrl+P … (AddonPage: QuickOpen)
    signal usesAsked(string word, string text, int line, int col)
    signal renameAsked(string params)  // json {file, line, col, to}
    signal findAll(string text)        // Ctrl+Shift+F in the editor (with the selected word)
    signal askedAi()                   // the question sent: show the chat

    readonly property var choice: JSON.parse(backend.editorChoice)
    readonly property string editorName: choice.chosen ? (choice.chosen.name || qsTr("the system's choice")) : ""
    readonly property int cut: path.lastIndexOf("/") + 1
    readonly property bool narrow: width < 640   // Code yourself with the chat beside: shorter texts in the heading
    readonly property bool canShow: !!info && !info.error
    readonly property bool dirty: canShow && !!unsaved[key]
    readonly property bool editorFocus: !!loader.item && loader.item.activeFocus
    readonly property int errors: loader.item && canShow ? loader.item.errors : 0
    readonly property int problems: loader.item && canShow ? loader.item.errors + loader.item.warnings : 0

    // ── the tabs ──
    function keyOf(n, p) { return n + "|" + p; }
    function tabOf(n, p) { return tabs.find(t => t.name === n && t.path === p) || null; }
    function dirtyIn(n) { return Object.keys(unsaved).filter(k => k.indexOf(n + "|") === 0).map(k => k.slice(n.length + 1)); }
    function latest(n) {   // the file that was open in the addon last
        return tabs.filter(t => t.name === n).reduce((a, t) => !a || t.used > a.used ? t : a, null);
    }
    function mark(map, k, on) {   // a changed copy, so that the bindings notice
        const m = Object.assign({}, map);
        if (on) m[k] = true; else delete m[k];
        return m;
    }
    function put(n, p, fields) {
        const t = tabOf(n, p);
        if (t) Object.assign(t, fields);
        if (n !== name || p !== path) return;
        if ("info" in fields) info = fields.info;
        if ("last" in fields) last = fields.last;
        if ("hash" in fields) baseHash = fields.hash;
        if ("conflict" in fields) conflict = fields.conflict;
    }
    function open(n, p, quiet) {
        let t = tabOf(n, p);
        if (!t) {
            t = { "name": n, "path": p, "info": null, "last": "", "hash": "", "conflict": false, "used": 0 };
            const old = tabs.filter(x => x.name === n && !unsaved[keyOf(n, x.path)] && x.path !== path).sort((a, b) => a.used - b.used);
            const drop = tabs.filter(x => x.name === n).length >= maxTabs ? old[0] : null;
            if (drop && loader.item) loader.item.closeTab(keyOf(n, drop.path));
            tabs = tabs.filter(x => x !== drop).concat([t]);
        }
        t.used = ++uses;
        leave = null;
        aiAsk = null;
        renAsk = null;
        info = null;
        name = n;
        path = p;
        last = t.last;
        baseHash = t.hash;
        conflict = t.conflict;
        info = t.info;
        if (canShow && loader.item)    // at once with what the page has; what changed on disk comes with the reading below
            loader.item.show(shown({ "keep": true }));
        if (!dirty)
            backend.readFile(n, p);
        if (!quiet)
            forceActiveFocus();
    }
    function shown(more) {             // what the page gets: the file + where to
        const d = Object.assign({ "key": key }, info, more);
        if (nextLine) d.line = nextLine;
        if (wantFocus) d.focus = true;
        nextLine = 0;
        wantFocus = false;
        return d;
    }
    function closeTab(p) {
        if (unsaved[keyOf(name, p)]) {
            if (p !== path) open(name, p);
            leave = { "what": "closetab", "path": p };
        } else
            dropTab(p);
    }
    function dropTab(p) {
        const k = keyOf(name, p), i = here.findIndex(t => t.path === p), next = here[i + 1] || here[i - 1];
        unsaved = mark(unsaved, k, false);
        const mine = p === path;
        if (mine && next) {
            wantFocus = true;
            open(next.name, next.path);
        }
        tabs = tabs.filter(t => !(t.name === name && t.path === p));
        if (loader.item) loader.item.closeTab(k);
        if (mine && !next) {
            leave = null;
            info = null;
            path = "";
            emptied();
        }
    }
    function closeOthers(p) { for (const t of here) if (t.path !== p && !unsaved[keyOf(name, t.path)]) dropTab(t.path); }
    function step(by) {
        const l = here, i = l.findIndex(t => t.path === path);
        if (l.length < 2) return;
        wantFocus = true;
        open(name, l[(i + by + l.length) % l.length].path);
    }
    function forget(names) {   // addons that are no longer in the list
        const gone = tabs.filter(t => names.indexOf(t.name) < 0);
        if (!gone.length) return;
        for (const t of gone) {
            unsaved = mark(unsaved, keyOf(t.name, t.path), false);
            if (loader.item) loader.item.closeTab(keyOf(t.name, t.path));
        }
        tabs = tabs.filter(t => gone.indexOf(t) < 0);
        if (names.indexOf(name) < 0) { leave = null; info = null; path = ""; name = ""; }
    }

    // the state was reread: read the file again, but not while something is unsaved (it would overwrite what you wrote)
    function reload() { if (path && !dirty && !saving) backend.readFile(name, path); }
    function discard() {
        unsaved = mark(unsaved, key, false);
        forced = key;                  // the next answer replaces the text in the page
        put(name, path, { "last": "", "conflict": false });
        backend.readFile(name, path);
    }
    function act(what) {
        if (what === "close") { if (path) closeTab(path); }
        else if (what === "next") step(1);
        else if (what === "prev") step(-1);
        else keyPressed(what);
    }
    function getText(cb) { if (loader.item && canShow) loader.item.getText(cb); else cb(""); }
    function focusCode() { if (loader.item && canShow) loader.item.focusEditor(); }
    function openExternal() {
        const err = backend.openFile(name, path, 1);
        if (err === "none")
            note(qsTr("No editor found. Install one, e.g. VS Code or Kate."));
        else if (err)
            note(qsTr("Could not open the editor: %1").arg(err));
    }
    function save(force) { if (canShow && (dirty || force)) saveTab(name, path, !!force); }
    function saveTab(n, p, force) {
        const k = keyOf(n, p), t = tabOf(n, p);
        if (!loader.item || !t || !t.info || savingNow[k])
            return;
        savingNow = mark(savingNow, k, true);
        loader.item.getSaveText(k, text => {
            if (text === null || text === undefined) {
                savingNow = mark(savingNow, k, false);
                return;
            }
            backend.saveFile(n, p, text, t.hash, t.info.encoding || "utf-8", force);
        });
    }
    function saveAll(n) {              // n = one addon, "" = all
        for (const t of tabs)
            if ((!n || t.name === n) && unsaved[keyOf(t.name, t.path)])
                saveTab(t.name, t.path, false);
    }
    // the window wants to close: ask once for all files with something unsaved
    function askClose() {
        const t = tabs.find(x => unsaved[keyOf(x.name, x.path)]);
        if (!t) { closeWindow(); return; }
        if (!dirty) showUnsaved(t.name, t.path);
        leave = { "what": "close" };
    }
    readonly property var leaveFiles: !leave ? [] : leave.what === "close" ? Object.keys(unsaved).map(k => k.slice(k.indexOf("|") + 1))
                                      : leave.what === "rename" ? dirtyIn(name) : [path]
    // Ctrl+click on the addon's own code: same file = to the line, otherwise that file
    function goTo(p, line) {
        if (p === path) {
            if (loader.item) loader.item.reveal(line);
        } else {
            nextLine = line || 0;
            wantFocus = true;
            open(name, p);
        }
    }
    // AI in the editor: "ask" waits for the question; unsaved is saved first (the AI reads the file on disk)
    function ai(d) {
        if (d.kind === "ask" && !d.question) {
            aiAsk = d;
            renAsk = null;
            aiField.text = "";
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
    function rename(d) {               // d = {line, col, to}: on the files on disk, so everything in the addon is saved first
        renAsk = null;
        if (dirtyIn(name).length)
            leave = { "what": "rename", "ren": d };
        else
            renameAsked(JSON.stringify(Object.assign({ "file": path }, d)));
    }
    function finish(l) {
        leave = null;
        if (!l)
            return;
        if (l.what === "ai")
            sendAi(l.ai);
        else if (l.what === "rename")
            renameAsked(JSON.stringify(Object.assign({ "file": path }, l.ren)));
        else if (l.what === "closetab")
            dropTab(l.path);
        else if (l.what === "close")
            closeWindow();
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
            if (fv.dirty)                      // came while typing: drop it (saved/thrown away is reread afterwards)
                return;
            const force = fv.forced === fv.key;
            if (fv.info && json === fv.last && !force)   // reread but unchanged: do not touch the view (the scroll stays)
                return;
            fv.forced = "";
            const d = JSON.parse(json);
            fv.put(n, p, { "last": json, "info": d, "hash": d.hash || "" });
            if (fv.canShow) {
                fv.used = true;
                if (loader.item) loader.item.show(fv.shown({ "force": force }));
            }
        }
        function onFileSaved(n, p, json) {
            const k = fv.keyOf(n, p);
            if (!fv.tabOf(n, p))
                return;
            fv.savingNow = fv.mark(fv.savingNow, k, false);
            const d = JSON.parse(json);
            if (d.ok) {
                fv.put(n, p, { "hash": d.hash, "conflict": false });
                if (loader.item) loader.item.markSaved(k);
                fv.note(qsTr("Saved %1.").arg(p));
                const l = fv.leave;
                if (!Object.keys(fv.savingNow).length) {
                    backend.refresh_one(n);   // the state (changed/not pushed) and the diff view are reread
                    if (l) fv.finish(l);
                }
                return;
            }
            fv.leave = null;                  // what waited does not happen
            if (n !== fv.name || p !== fv.path)
                fv.showUnsaved(n, p);
            if (d.error === "conflict")
                fv.put(n, p, { "conflict": true });
            else
                fv.note(qsTr("Could not save %1: %2").arg(p).arg(d.error));
        }
    }
    Keys.onEscapePressed: fv.back()

    TabStrip {
        id: strip
        anchors { top: parent.top; left: parent.left; right: parent.right }
        visible: fv.here.length > 1
        height: visible ? 34 : 0
        tabs: fv.here
        current: fv.path
        unsaved: fv.dirtyIn(fv.name)
        onPicked: (p) => { fv.wantFocus = true; if (p !== fv.path) fv.open(fv.name, p); }
        onClosed: (p) => fv.closeTab(p)
        onClosedOthers: (p) => fv.closeOthers(p)
    }
    // ── the heading: ← Files, the path, the state, Save, Open in … ──
    Item {
        id: head
        anchors { top: strip.bottom; left: parent.left; right: parent.right }
        height: 44
        Btn {
            id: backBtn
            visible: fv.showBack
            width: visible ? implicitWidth : 0
            anchors { left: parent.left; leftMargin: fv.showBack ? -8 : 0; verticalCenter: parent.verticalCenter }
            text: "← " + qsTr("Files")
            onClicked: fv.back()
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
            wrapMode: Text.WordWrap    // narrow editor: two lines
            maximumLineCount: 2
            text: fv.conflict ? qsTr("%1 has been changed elsewhere since you opened it.").arg(fv.path.slice(fv.cut))
                  : fv.leave && fv.leave.what === "ai" ? qsTr("Save first, so that %1 sees what you have written.").arg(backend.aiName)
                  : fv.leave && fv.leave.what === "rename" ? qsTr("Save first – the name is changed in the files on disk.")
                  : fv.leaveFiles.length > 1 ? qsTr("You have unsaved changes in %1 files: %2").arg(fv.leaveFiles.length).arg(fv.leaveFiles.join(", "))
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
                text: fv.conflict ? qsTr("Save anyway") : fv.leave && fv.leave.what === "ai" ? qsTr("Save and ask")
                      : fv.leave && fv.leave.what === "rename" ? qsTr("Save and continue") : fv.leaveFiles.length > 1 ? qsTr("Save all") : qsTr("Save")
                onClicked: {
                    if (!fv.conflict && fv.leave && fv.leave.what === "close") fv.saveAll("");
                    else if (!fv.conflict && fv.leave && fv.leave.what === "rename") fv.saveAll(fv.name);
                    else fv.save(fv.conflict);
                }
            }
            Btn {
                soft: true
                visible: fv.conflict || !(fv.leave && (fv.leave.what === "ai" || fv.leave.what === "rename"))
                text: fv.conflict ? qsTr("Read it again") : qsTr("Throw away")
                onClicked: {
                    const l = fv.conflict ? null : fv.leave;
                    if (!l) fv.discard();
                    fv.leave = null;
                    if (l) fv.finish(l);
                }
            }
            Btn {
                text: qsTr("Keep editing")
                onClicked: { fv.leave = null; fv.put(fv.name, fv.path, { "conflict": false }); if (loader.item) loader.item.focusEditor(); }
            }
        }
    }

    // ── "Ask AI …": the question about the selected lines – or Rename (F2): the new name ──
    Rectangle {
        id: aiRow
        visible: !!fv.aiAsk || !!fv.renAsk
        anchors { top: ask.visible ? ask.bottom : head.bottom; topMargin: 8; left: parent.left; right: parent.right }
        height: visible ? 48 : 0
        radius: 6
        color: "#121925"
        border.width: 1
        border.color: "#1F2836"
        Keys.onEscapePressed: { fv.aiAsk = null; fv.renAsk = null; if (loader.item) loader.item.focusEditor(); }
        Text {
            id: aiWhere
            anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
            text: fv.renAsk ? qsTr("Rename %1 to:").arg(fv.renAsk.word) : !fv.aiAsk ? "" : fv.aiAsk.from === fv.aiAsk.to ? qsTr("Ask %1 about line %2:").arg(backend.aiName).arg(fv.aiAsk.from)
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
            hint: fv.renAsk ? qsTr("New name …  (you see what changes first)") : qsTr("Your question …  (Enter sends, Esc closes)")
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
                text: fv.renAsk ? qsTr("Show what happens") : qsTr("Ask")
                onClicked: {
                    if (fv.renAsk && aiField.text.trim() !== "") {
                        const r = { "line": fv.renAsk.line, "col": fv.renAsk.col, "to": aiField.text.trim() };
                        aiField.text = "";
                        fv.rename(r);
                        return;
                    }
                    if (!fv.aiAsk || aiField.text.trim() === "")
                        return;
                    const d = Object.assign({}, fv.aiAsk, { "question": aiField.text.trim() });
                    aiField.text = "";
                    fv.ai(d);
                }
            }
            Btn {
                text: qsTr("Cancel")
                onClicked: { fv.aiAsk = null; fv.renAsk = null; if (loader.item) loader.item.focusEditor(); }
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
            onLoaded: { edBox.snap(); if (fv.canShow) item.show(fv.shown({})); }
        }
    }
    Connections {
        target: loader.item
        ignoreUnknownSignals: true
        function onSaveRequested() { fv.save(false); }
        function onLintRequested(key, text, version) { if (key === fv.key) backend.lintFile(fv.name, fv.path, text, version); }
        function onDirtySet(key, unsaved) { fv.unsaved = fv.mark(fv.unsaved, key, unsaved); }
        function onKeyPressed(what) { fv.act(what); }
        function onUsesRequested(d) { loader.item.getText(text => fv.usesAsked(d.word, text || "", d.line, d.col)); }
        function onRenameRequested(d) {
            if (!d.word) { fv.note(qsTr("Put the cursor on a name first.")); return; }
            fv.aiAsk = null;
            fv.renAsk = d;
            aiField.text = d.word;
            Qt.callLater(() => { aiField.field.forceActiveFocus(); aiField.field.selectAll(); });
        }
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
