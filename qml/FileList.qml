// The Files tab (Dec 2026): what the toc files load, in load order (the XML files' contents indented under them), from
// backend.fileList → filesReady (gcpanel/tocfiles.py). One heading per toc (each toc = an addon of its own in the game).
// What needs doing shows: missing files (red) and .lua/.xml that no toc loads (yellow). Libs and other
// files are collapsed. Click on a file (or the toc heading) → openFile(path relative to the addon's folder) → the read view (FileView).
// Right-click → ContextMenu: show, open in the editor, the toc plan, copy path (full / in the addon), show in the file manager.
// "+ New file" at the top → newFile(the folder: the open file's, otherwise the first toc file's) → PlanPop (New file).
// compact (Code yourself: the list as a narrow column beside the editor): the toc path and the links are hidden (they are in the right-click),
// the state words become a dot; current = the file open in the editor (highlighted).
// Search all files (the field at the top, Ctrl+Shift+F): backend.searchFiles → searchReady (gcpanel/search.py); the hits
// replace the list while something is in the field, click → openAt(file, line). Aa = match case, ab = whole words, .* = pattern.
// ⇄ → the replace row: "Replace all …" → replaceAll(params) → PlanPop "replace" (the diff is shown first, nothing is committed).
import QtQuick
import "Goblin" as G
import "status.js" as S
import "rows.js" as Rows

Item {
    id: fl
    property string name: ""
    property var info: null          // tocfiles.files as an object, or {error}
    property string loadedFor: ""
    property bool showLibs: false
    property bool showOther: false
    signal openFile(string path)
    signal tocAction(string what)    // "tocadd:<file>" | "tocremove:<file>" → PlanPop (gcpanel/tocedit.py)
    signal note(string text)
    signal newFile(string dir)
    signal openAt(string path, int line)
    signal replaceAll(string params)   // json {query, replace, case, regex, word}
    property bool compact: false
    property string current: ""       // the file shown in the editor
    property var menuRow: null        // the row the right-click menu applies to

    readonly property var rows: build(info, showLibs, showOther)
    onRowsChanged: Rows.sync(rowModel, rows, r => r.kind + ":" + (r.full || r.text || ""))

    // ── search all files ──
    property bool sCase: false
    property bool sWord: false
    property bool sRegex: false
    property bool showReplace: false
    property int searchSeq: 0
    property var found: null          // search.find, or null
    property string optHint: ""       // what the button under the mouse does (Aa, ab, .*, ⇄) – in the line under the field
    // where a name is used (Shift+F12 in the editor): the same list, from luarefs.uses – first the certain ones, then "maybe"
    property string usesOf: ""
    readonly property bool searching: searchField.text !== "" || usesOf !== ""
    function showUses(word, path, text, line, col) {
        searchField.text = "";
        found = null;
        showReplace = false;
        usesOf = word || "?";
        searchSeq = backend.findUses(name, path, text, line, col);
    }
    function closeUses() { usesOf = ""; found = null; }
    readonly property var hitRows: buildHits(found)
    function nFiles(n) {      // "1 fil" / "3 filer"
        return n === 1 ? qsTr("1 file") : qsTr("%1 files").arg(n);
    }
    function search(text) {   // Ctrl+Shift+F: the field gets focus (with the selected word if there is one)
        if (text)
            searchField.text = text;
        searchField.field.forceActiveFocus();
        searchField.field.selectAll();
        searchAgain();
    }
    function searchAgain() {
        if (usesOf && !searchField.text)
            return;
        usesOf = "";
        if (!searchField.text) {
            found = null;
            return;
        }
        searchSeq = backend.searchFiles(name, searchField.text, JSON.stringify({ "case": sCase, "word": sWord, "regex": sRegex }));
    }
    function buildHits(d) {
        const out = [];
        if (!d)
            return out;
        const add = files => {
            for (const f of files) {
                out.push({ kind: "file", file: f.file, n: f.hits.length });
                for (const h of f.hits)
                    out.push({ kind: "hit", file: f.file, line: h.line, col: h.col, text: h.text, spans: h.spans });
            }
        };
        add(d.files);
        if (d.maybe && d.maybe.length) {
            out.push({ kind: "head", text: qsTr("Maybe – same name, but it cannot be told from the code") });
            add(d.maybe);
        }
        return out;
    }
    function esc(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
    function hitHtml(r) {
        let out = "", at = 0;
        for (const sp of r.spans) {
            out += esc(r.text.slice(at, sp[0])) + "<b><font color=\"" + accent.text + "\">" + esc(r.text.slice(sp[0], sp[1])) + "</font></b>";
            at = sp[1];
        }
        return out + esc(r.text.slice(at));
    }
    onSCaseChanged: searchAgain()
    onSWordChanged: searchAgain()
    onSRegexChanged: searchAgain()
    Timer { id: searchTimer; interval: 250; onTriggered: fl.searchAgain() }
    readonly property int missingCount: info && info.missing ? info.missing : 0
    readonly property int unlistedCount: info && info.unlisted ? info.unlisted.length : 0

    function load(force) {
        if (!name || (!force && loadedFor === name))
            return;
        if (loadedFor !== name) {
            info = null;
            showLibs = false;
            showOther = false;
        }
        if (loadedFor !== name) {
            searchField.text = "";
            found = null;
            showReplace = false;
            replaceField.text = "";
            usesOf = "";
        }
        loadedFor = name;
        backend.fileList(name);
        if (searching)
            searchAgain();   // the files may have changed (e.g. after Replace all)
    }
    function base(path, dir) {
        return dir && path.indexOf(dir + "/") === 0 ? path.slice(dir.length + 1) : path;
    }
    function dirOf(p) {
        const i = p.lastIndexOf("/");
        return i < 0 ? "" : p.slice(0, i);
    }
    // flat list of rows: {kind: toc|file|section|group|note, …}
    function build(d, libs, other) {
        const out = [];
        if (!d || d.error)
            return out;
        for (const t of d.tocs) {
            const dir = dirOf(t.toc);
            let libCount = t.files.filter(f => f.lib).length;
            let hideShown = false;   // "▾ hide libs" only on the first
            out.push({ kind: "toc", title: t.title || t.toc.split("/").pop().replace(/\.toc$/i, ""), path: t.toc, full: t.toc,
                       git: t.git, missing: t.missingToc, count: t.files.length });
            let libTop = -1;   // the depth for the lib row shown when libs are collapsed
            for (const f of t.files) {
                if (f.lib && !libs && !f.missing) {
                    if (libTop >= 0 && f.depth > libTop)
                        continue;
                    libTop = f.depth;
                    out.push({ kind: "file", path: base(f.path, dir), full: f.path, depth: f.depth, git: f.git, missing: false,
                               lib: true, libToggle: libCount });
                    libCount = 0;   // the count only on the first
                    continue;
                }
                libTop = -1;
                out.push({ kind: "file", path: base(f.path, dir), full: f.path, depth: f.depth, git: f.git, missing: f.missing,
                           lib: f.lib, libToggle: f.lib && libs && !hideShown && (hideShown = true) ? -1 : 0 });
            }
            if (!t.files.length && !t.missingToc)
                out.push({ kind: "note", text: qsTr("The toc file lists no files.") });
        }
        if (d.unlisted.length) {
            out.push({ kind: "section", text: qsTr("Never loaded"), tone: "warn",
                       hint: qsTr("These are in the folder but no toc file lists them, so the game never runs them.") });
            for (const f of d.unlisted)
                out.push({ kind: "file", path: f.path, full: f.path, depth: 0, git: f.git, missing: false, lib: false, unlisted: true });
        }
        if (d.other.length) {
            const n = d.other.reduce((s, o) => s + (o.dir ? o.count : 1), 0);
            out.push({ kind: "section", text: qsTr("Other files"), tone: "", toggle: true, open: other,
                       hint: fl.nFiles(n) });
            if (other)
                for (const o of d.other)
                    out.push(o.dir ? { kind: "group", path: o.dir, full: o.dir, count: o.count, changed: o.changed }
                                   : { kind: "file", path: o.path, full: o.path, depth: 0, git: o.git, missing: false, lib: false });
        }
        return out;
    }

    Connections {
        target: backend
        function onFilesReady(n, json) { if (n === fl.name) fl.info = JSON.parse(json); }
        function onUsesReady(n, seq, json) {
            if (n !== fl.name || seq !== fl.searchSeq || !fl.usesOf) return;
            fl.found = JSON.parse(json);
            if (fl.found.name) fl.usesOf = fl.found.name;
        }
        function onSearchReady(n, seq, json) { if (n === fl.name && seq === fl.searchSeq && fl.searching) fl.found = JSON.parse(json); }
    }
    onNameChanged: if (visible) load(false)
    onVisibleChanged: if (visible) load(true)

    function dirOfCurrent() {
        if (current)
            return dirOf(current);
        return info && info.tocs && info.tocs.length ? dirOf(info.tocs[0].toc) : "";
    }

    // "+ New file" at the top right
    Btn {
        id: newBtn
        anchors { top: parent.top; right: parent.right; rightMargin: 6 }
        implicitHeight: 28
        text: "+ " + qsTr("New file")
        onClicked: fl.newFile(fl.dirOfCurrent())
    }

    // what needs doing, one line at the top (only when something deviates)
    Row {
        id: summary
        // narrow list (Code yourself): no room beside "+ New file" – the headings in the list say the same thing
        visible: !fl.compact && (fl.missingCount > 0 || fl.unlistedCount > 0)
        anchors { left: parent.left; verticalCenter: newBtn.verticalCenter }
        spacing: 10
        Text {
            visible: fl.missingCount > 0
            text: qsTr("%1 missing").arg(fl.missingCount)
            color: accent.errorBright
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        Text {
            visible: fl.missingCount > 0 && fl.unlistedCount > 0
            text: "·"
            color: "#566173"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        Text {
            visible: fl.unlistedCount > 0
            text: qsTr("%1 never loaded").arg(fl.unlistedCount)
            color: S.color("warn", accent)
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
    }

    // ── the search field (and the replace row) under "+ New file" ──
    Column {
        id: searchBox
        anchors { top: newBtn.bottom; topMargin: 6; left: parent.left; right: parent.right; rightMargin: 6 }
        spacing: 4
        G.FlatField {
            id: searchField
            v2: true
            v2Color: "#11161F"
            width: parent.width
            height: 30
            fontSize: G.Type.small
            hint: qsTr("Search in all files …")
            field.anchors.rightMargin: opts.width + 10   // the text (and the placeholder) ends before Aa ab .* ⇄
            onEdited: searchTimer.restart()
            onAccepted: fl.searchAgain()
            Keys.onEscapePressed: { text = ""; fl.closeUses(); }
            Keys.onDownPressed: hits.forceActiveFocus()
            // Aa ab .* ⇄ at the right of the field
            Row {
                id: opts
                anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                spacing: 2
                Repeater {
                    model: [["Aa", "sCase", qsTr("Match case")], ["ab", "sWord", qsTr("Whole word")],
                            [".*", "sRegex", qsTr("Pattern (regular expression)")], ["⇄", "showReplace", qsTr("Replace")]]
                    delegate: Rectangle {
                        required property var modelData
                        readonly property bool on: fl[modelData[1]]
                        width: 22
                        height: 20
                        radius: 3
                        color: on ? "#26344D" : optArea.containsMouse ? "#1A2130" : "transparent"
                        Text {
                            anchors.centerIn: parent
                            text: parent.modelData[0]
                            color: parent.on ? "#E6ECF5" : "#6B778A"
                            font.family: "IBM Plex Mono"
                            font.pixelSize: G.Type.meta
                        }
                        MouseArea {
                            id: optArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: fl[parent.modelData[1]] = !fl[parent.modelData[1]]
                            onContainsMouseChanged: fl.optHint = containsMouse ? parent.modelData[2] : ""
                        }
                    }
                }
            }
        }
        Item {
            visible: fl.showReplace
            width: parent.width
            height: 30
            G.FlatField {
                id: replaceField
                v2: true
                v2Color: "#11161F"
                anchors { left: parent.left; right: replaceBtn.left; rightMargin: 4 }
                height: 30
                fontSize: G.Type.small
                hint: qsTr("Replace with …")
                onAccepted: replaceBtn.go()
            }
            Btn {
                id: replaceBtn
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                implicitHeight: 28
                soft: true
                enabledState: !!fl.found && fl.found.total > 0
                text: qsTr("Replace all …")
                function go() {
                    if (enabledState)
                        fl.replaceAll(JSON.stringify({ "query": searchField.text, "replace": replaceField.text,
                                                       "case": fl.sCase, "regex": fl.sRegex, "word": fl.sWord }));
                }
                onClicked: go()
            }
        }
    }

    // ── the hits (while something is in the search field) ──
    Text {
        id: hitSum
        visible: fl.searching || fl.optHint !== ""
        anchors { top: searchBox.bottom; topMargin: 8; left: parent.left; right: usesX.visible ? usesX.left : parent.right; rightMargin: 6 }
        elide: Text.ElideRight
        text: fl.optHint ? fl.optHint
              : !fl.found ? qsTr("Searching …")
              : fl.found.error ? fl.found.error
              : fl.usesOf ? (fl.found.total === 1 ? qsTr("%1 is used in 1 place").arg(fl.usesOf) : qsTr("%1 is used in %2 places").arg(fl.usesOf).arg(fl.found.total))
              : fl.found.total === 0 ? qsTr("Nothing found.")
              : fl.found.more ? qsTr("The first %1 matches in %2 files").arg(fl.found.total).arg(fl.found.files.length)
              : fl.found.total === 1 ? qsTr("1 match")
              : fl.found.files.length === 1 ? qsTr("%1 matches in one file").arg(fl.found.total)
              : qsTr("%1 matches in %2 files").arg(fl.found.total).arg(fl.found.files.length)
        color: fl.optHint ? "#9AA6B8" : fl.found && fl.found.error ? accent.errorBright : "#6B778A"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.meta + 1
    }
    Text {   // closes "where is it used": back to the files
        id: usesX
        visible: fl.usesOf !== ""
        anchors { right: parent.right; rightMargin: 8; verticalCenter: hitSum.verticalCenter }
        text: "×"
        color: usesArea.containsMouse ? "#FFFFFF" : "#7D899C"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.small + 2
        MouseArea { id: usesArea; anchors { fill: parent; margins: -6 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: fl.closeUses() }
    }
    ListView {
        id: hits
        visible: fl.searching
        anchors { top: hitSum.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: fl.hitRows
        keyNavigationEnabled: true
        G.FastWheel { flick: hits }
        Keys.onReturnPressed: if (currentIndex >= 0 && fl.hitRows[currentIndex].kind === "hit") fl.openAt(fl.hitRows[currentIndex].file, fl.hitRows[currentIndex].line)
        Keys.onEscapePressed: fl.closeUses()
        Keys.onUpPressed: { if (currentIndex <= 0) searchField.field.forceActiveFocus(); else decrementCurrentIndex(); }
        delegate: Item {
            id: hrow
            required property var modelData
            required property int index
            readonly property var r: modelData
            width: hits.width - 12
            height: r.kind === "head" ? headT.implicitHeight + 24 : r.kind === "file" ? (index === 0 ? 24 : 34) : 22
            Text {
                id: headT
                visible: hrow.r.kind === "head"
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                wrapMode: Text.WordWrap
                text: hrow.r.kind === "head" ? hrow.r.text : ""
                color: S.color("warn", accent)
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.meta + 1
            }
            Rectangle {
                visible: hrow.r.kind === "hit" && (hitArea.containsMouse || (hits.activeFocus && hits.currentIndex === hrow.index))
                anchors { fill: parent; leftMargin: -6; rightMargin: -6 }
                radius: 3
                color: "#10151E"
            }
            Text {   // the file
                visible: hrow.r.kind === "file"
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; bottomMargin: 4 }
                elide: Text.ElideLeft
                text: hrow.r.kind === "file" ? fl.esc(hrow.r.file) + "  <font color=\"#566173\">" + hrow.r.n + "</font>" : ""
                textFormat: Text.StyledText
                color: "#C9D2DE"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta + 1
            }
            Row {   // the line
                visible: hrow.r.kind === "hit"
                anchors { left: parent.left; leftMargin: 4; right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 8
                Text {
                    width: 28
                    horizontalAlignment: Text.AlignRight
                    text: hrow.r.kind === "hit" ? hrow.r.line : ""
                    color: "#3F4A5C"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    width: parent.width - 36
                    elide: Text.ElideRight
                    text: hrow.r.kind === "hit" ? fl.hitHtml(hrow.r) : ""
                    textFormat: Text.StyledText
                    color: "#9AA6B8"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta + 1
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            MouseArea {
                id: hitArea
                visible: hrow.r.kind === "hit"
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: { hits.currentIndex = hrow.index; fl.openAt(hrow.r.file, hrow.r.line); }
            }
        }
    }

    ListView {
        id: view
        anchors { top: hitSum.visible ? hitSum.bottom : searchBox.bottom; topMargin: 4; left: parent.left; right: parent.right; bottom: parent.bottom }
        visible: !fl.searching
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: ListModel { id: rowModel }
        G.FastWheel { flick: view }
        delegate: Item {
            id: row
            required property string d
            readonly property var modelData: JSON.parse(d)
            required property int index
            readonly property var r: modelData
            readonly property bool toggles: r.kind === "section" && !!r.toggle
            readonly property bool opens: (r.kind === "file" || r.kind === "toc") && !r.missing
            readonly property bool clickable: toggles || opens
            width: view.width - 12
            height: r.kind === "toc" ? (index === 0 ? 36 : 48) : r.kind === "section" ? 52 : 28
            readonly property bool isCurrent: row.r.kind === "file" && !!fl.current && row.r.full === fl.current
            Rectangle {
                visible: (row.opens && fileArea.containsMouse && row.r.kind === "file") || row.isCurrent
                anchors { fill: parent; leftMargin: -6; rightMargin: -6 }
                radius: 4
                color: row.isCurrent ? "#141B27" : "#10151E"
                Rectangle { visible: row.isCurrent; width: 2; height: parent.height - 8; anchors.verticalCenter: parent.verticalCenter; radius: 1; color: accent.color }
            }

            // ── heading per toc ──
            Item {
                visible: row.r.kind === "toc"
                anchors.fill: parent
                Text {
                    id: tocTitle
                    anchors { left: parent.left; bottom: parent.bottom; bottomMargin: 7 }
                    text: row.r.title || ""
                    color: "#E6ECF5"
                    font.family: "IBM Plex Sans"
                    font.weight: Font.Medium
                    font.pixelSize: G.Type.small + 1
                }
                Text {
                    visible: !fl.compact
                    anchors { left: tocTitle.right; leftMargin: 10; baseline: tocTitle.baseline; right: tocMark.left; rightMargin: 12 }
                    elide: Text.ElideMiddle
                    text: (row.r.path || "") + (row.r.count !== undefined ? "  ·  " + fl.nFiles(row.r.count) : "")
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
                Text {
                    id: tocMark
                    anchors { right: parent.right; baseline: tocTitle.baseline }
                    text: row.r.missing ? qsTr("missing") : fl.markText(row.r.git)
                    color: row.r.missing ? accent.errorBright : "#6FA8F0"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#161D29" }
            }

            // ── section (Never loaded, Other files) ──
            Item {
                visible: row.r.kind === "section"
                anchors.fill: parent
                Text {
                    id: secTitle
                    anchors { left: parent.left; bottom: parent.bottom; bottomMargin: 8 }
                    text: (row.r.toggle ? (row.r.open ? "▾ " : "▸ ") : "") + (row.r.text || "")
                    color: row.r.tone ? S.color(row.r.tone, accent) : fileArea.containsMouse ? "#E6ECF5" : "#C9D2DE"
                    font.family: "IBM Plex Sans"
                    font.weight: Font.Medium
                    font.pixelSize: G.Type.small + 1
                }
                Text {
                    anchors { left: secTitle.right; leftMargin: 10; right: parent.right; baseline: secTitle.baseline }
                    elide: Text.ElideRight
                    text: row.r.hint || ""
                    color: "#566173"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#161D29" }
            }

            // ── a file (or a folder with many other files) ──
            Item {
                visible: row.r.kind === "file" || row.r.kind === "group"
                anchors.fill: parent
                readonly property string p: row.r.path || ""
                readonly property int cut: p.lastIndexOf("/") + 1
                Text {
                    id: dirText
                    x: (row.r.depth || 0) * 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: row.r.kind === "group" ? parent.p + "/" : parent.p.slice(0, parent.cut)
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta + 1
                }
                Text {
                    id: nameText
                    anchors { left: dirText.right; verticalCenter: parent.verticalCenter }
                    width: Math.min(implicitWidth, (actText.visible ? actText.x : fileMark.x) - x - 12 - (libText.visible ? libText.width + 16 : 0))
                    elide: Text.ElideRight
                    text: row.r.kind === "group" ? fl.nFiles(row.r.count) : parent.p.slice(parent.cut)
                    color: row.r.missing ? accent.errorBright
                           : row.r.kind === "group" ? "#7D899C"
                           : row.r.lib ? (fileArea.containsMouse ? "#C9D2DE" : "#7D899C")
                           : fileArea.containsMouse ? "#FFFFFF" : "#D9E0EA"
                    font.family: row.r.kind === "group" ? "IBM Plex Sans" : "IBM Plex Mono"
                    font.pixelSize: G.Type.meta + 1
                }
                // "▸ 52 in libs" / "▾ hide libs": its own click area (the row itself opens the file)
                Text {
                    id: libText
                    visible: !!row.r.libToggle
                    anchors { left: nameText.right; leftMargin: 16; verticalCenter: parent.verticalCenter }
                    text: row.r.libToggle > 0 ? qsTr("▸ %1 in libs").arg(row.r.libToggle) : qsTr("▾ hide libs")
                    color: libArea.containsMouse ? "#E6ECF5" : "#7D899C"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                    z: 2
                    MouseArea {
                        id: libArea
                        anchors { fill: parent; margins: -6 }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: fl.showLibs = !fl.showLibs
                    }
                }
                // what can be done about the warning: a plan shown first (nothing changes until OK)
                Text {
                    id: actText
                    visible: !fl.compact && row.r.kind === "file" && (!!row.r.unlisted || row.r.missing)
                    anchors { right: fileMark.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    text: row.r.missing ? qsTr("Remove from toc") : qsTr("Add to toc")
                    color: actArea.containsMouse ? accent.hover : accent.text
                    font.family: "IBM Plex Sans"
                    font.weight: Font.Medium
                    font.pixelSize: G.Type.meta + 1
                    z: 2
                    MouseArea {
                        id: actArea
                        anchors { fill: parent; margins: -6 }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: fl.tocAction((row.r.missing ? "tocremove:" : "tocadd:") + row.r.full)
                    }
                }
                Text {
                    id: fileMark
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    readonly property string full: row.r.missing ? qsTr("missing")
                          : row.r.unlisted ? qsTr("not in toc") + (row.r.git ? " · " + fl.markText(row.r.git) : "")
                          : row.r.kind === "group" ? (row.r.changed ? qsTr("%1 changed").arg(row.r.changed) : "")
                          : fl.markText(row.r.git)
                    text: fl.compact ? (full ? "●" : "") : full   // narrow column: only a dot in the state's colour
                    color: row.r.missing ? accent.errorBright : row.r.unlisted ? S.color("warn", accent) : "#6FA8F0"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                }
            }

            Text {
                visible: row.r.kind === "note"
                anchors.verticalCenter: parent.verticalCenter
                text: row.r.text || ""
                color: "#566173"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }

            MouseArea {
                id: fileArea
                anchors.fill: parent
                z: -1   // under the libs text's own click area
                readonly property bool menus: row.r.kind === "file" || row.r.kind === "toc" || row.r.kind === "group"
                hoverEnabled: row.clickable
                enabled: row.clickable || menus
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                cursorShape: row.clickable ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: (mouse) => {
                    if (mouse.button === Qt.RightButton) {
                        if (menus) fl.showMenu(row.r, fileArea, mouse.x, mouse.y);
                    } else if (row.toggles)
                        fl.showOther = !fl.showOther;
                    else if (row.opens)
                        fl.openFile(row.r.full);
                }
            }
        }
        footer: Text {
            visible: view.count === 0
            topPadding: 16
            text: fl.info && fl.info.error ? qsTr("Could not read the files: %1").arg(fl.info.error) : qsTr("Reading …")
            color: "#566173"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
    }
    Scroll { flick: view }

    // ── the right-click menu ──
    ContextMenu {
        id: menu
        overlay: fl
        onPicked: (id) => fl.menuPicked(id)
    }
    Connections {
        target: backend
        function onFileShown(n, err) {
            if (n === fl.name && err)
                fl.note(err === "none" ? qsTr("No file manager found.") : qsTr("Could not open the folder: %1").arg(err));
        }
    }
    function showMenu(r, item, x, y) {
        menuRow = r;
        const ch = JSON.parse(backend.editorChoice).chosen;
        const file = r.kind !== "group" && !r.missing;
        const l = [];
        if (file) {
            l.push({ "id": "view", "text": qsTr("Show here") });
            if (ch)
                l.push({ "id": "open", "text": qsTr("Open in %1").arg(ch.name || qsTr("the system's choice")) });
        }
        if (r.unlisted)
            l.push({ "id": "tocadd", "text": qsTr("Add to toc"), "accent": true });
        if (r.missing)
            l.push({ "id": "tocremove", "text": qsTr("Remove from toc"), "accent": true });
        if (l.length)
            l.push({ "sep": true });
        l.push({ "id": "copy", "text": qsTr("Copy path") });
        l.push({ "id": "copyrel", "text": qsTr("Copy path in the addon") });
        l.push({ "sep": true });
        l.push({ "id": "folder", "text": file ? qsTr("Show in the file manager") : qsTr("Open the folder") });
        menu.popup(item, x, y, l);
    }
    function menuPicked(id) {
        const r = menuRow;
        if (!r)
            return;
        if (id === "view")
            openFile(r.full);
        else if (id === "open") {
            const err = backend.openFile(name, r.full, 1);
            if (err)
                note(err === "none" ? qsTr("No editor found. Install one, e.g. VS Code or Kate.") : qsTr("Could not open the editor: %1").arg(err));
        } else if (id === "tocadd" || id === "tocremove")
            tocAction(id + ":" + r.full);
        else if (id === "copy" || id === "copyrel") {
            const text = id === "copy" ? backend.fullPath(name, r.full) : r.full;
            backend.copyText(text);
            note(qsTr("Copied: %1").arg(text));
        } else if (id === "folder")
            backend.showInFolder(name, r.full);
    }

    function markText(g) {
        return g === "changed" ? qsTr("changed") : g === "new" ? qsTr("new") : "";
    }
}
