// Push, Release to CurseForge, New addon, the toc plans (Add to toc / Remove from toc, from the Files tab) and New file
// (the file + possibly the line in the toc; opened in the editor once created):
// the form at the top, the preview of the plan below, and the button that
// runs exactly the plan shown (release.Plan: computed → describe() shown → execute()). If something changes in the form
// the plan must be shown again before it can run.
import QtQuick
import "Goblin" as G

Pop {
    id: pp
    property string kind                 // push | pull | release | newaddon | tocadd | tocremove | newfile
    property string file                 // tocadd/tocremove: the file (relative to the addon's folder); newfile: suggested folder
    property bool addToc: true           // newfile: add the file to the toc file
    property bool addTocSet: false       // newfile: the user has ticked/unticked it themselves (otherwise by the file extension)
    property int tocIdx: 0               // tocadd: chosen toc file in info.tocs
    property var after: null             // tocadd: row index to put the line after, -1 = first, null = last
    property string name
    property var info: ({})
    property int token: 0
    property string phase: ""            // planning | ready | running | done
    property bool ok: false
    property bool fresh: false
    property string html
    property string part: "patch"
    property bool slugAuto: true
    property bool suggesting: false
    property var folders: null           // adopt: adopt.candidates() (null = being read)
    property string pick: ""             // adopt: chosen folder
    property bool showAll: false         // adopt: also addons written by others
    property var bases: []               // newaddon: installed addons to build on (backend.baseScan)
    property string base: ""             // newaddon: chosen addon to build on ("" = own addon)
    signal openAddon(string name)
    signal openFile(string name, string path)   // newfile: the created file → the editor

    readonly property bool local: kind === "push" && !!info.local
    readonly property bool tocForm: kind === "tocadd" || (kind === "newfile" && addToc)
    readonly property var tocInfo: tocForm && info.tocs && info.tocs.length ? info.tocs[Math.min(tocIdx, info.tocs.length - 1)] : null
    title: local ? qsTr("Save a version of %1").arg(name) : kind === "push" ? qsTr("Push %1").arg(name)
         : kind === "pull" ? qsTr("Pull %1").arg(name)
         : kind === "release" ? qsTr("Release %1 to CurseForge").arg(name)
         : kind === "tocadd" ? qsTr("Add to the toc") : kind === "tocremove" ? qsTr("Remove from the toc")
         : kind === "newfile" ? qsTr("New file in %1").arg(name)
         : kind === "replace" ? qsTr("Replace in %1").arg(name)
         : kind === "rename" ? qsTr("Rename in %1").arg(name)
         : kind === "removeaddon" ? qsTr("Remove %1").arg(name)
         : kind === "rollback" ? qsTr("Back to version %1").arg(file)
         : kind === "dropunreleased" ? qsTr("Remove the unreleased commits in %1").arg(name)
         : kind === "curseforge" ? qsTr("Release %1 to CurseForge – set up").arg(name)
         : kind === "adopt" ? qsTr("Add an addon you already have")
         : kind === "helper" ? qsTr("The GoblinAddon helper") : kind === "helperremove" ? qsTr("Remove the GoblinAddon helper")
         : kind === "zip" ? qsTr("Zip %1").arg(name) : qsTr("New addon")
    sub: local ? qsTr("Saves the changes as a new version, only on this computer (no GitHub).")
       : kind === "push" ? qsTr("Sends %1 to GitHub (main). Nothing is tagged.").arg(name)
       : kind === "pull" ? qsTr("Takes down what is on GitHub but not on this computer. Below you see what differs before anything changes.")
       : kind === "release" ? qsTr("A new tag uploads to CurseForge. Read the preview carefully before you release.")
       : kind === "tocadd" ? qsTr("%1 is in the folder but the game never loads it. The toc file decides the order the files are loaded in.").arg(file)
       : kind === "tocremove" ? qsTr("The toc lists %1, but the file does not exist – the game reports an error for it.").arg(file)
       : kind === "newfile" ? qsTr("The path in the addon's folder. You see what is done before anything is created; the file then opens in the editor.")
       : kind === "replace" ? qsTr("Every match in the addon's files is replaced. Read the changes below before you replace.")
       : kind === "rename" ? qsTr("The same name in other places is only changed where it is the same thing. Read the changes below first.")
       : kind === "removeaddon" ? qsTr("%1 is taken out of GoblinAddon's list. Its repo on GitHub is never touched.").arg(name)
       : kind === "zip" ? qsTr("The addon as players get it, in a zip you can upload or share. The addon's files are not changed.")
       : kind === "adopt" ? qsTr("A folder in AddOns that is not in the list. GoblinAddon reads the addon and fills in the rest – its files are never changed.")
       : kind === "helper" ? qsTr("A small addon in the game's AddOns folder. Only its own folder is written; your addons are not touched.")
       : kind === "helperremove" ? qsTr("Only the helper's own folder in AddOns is deleted.")
       : kind === "curseforge" ? qsTr("Once, then Release uploads every new version by itself. Nothing is done until you press the button.")
       : kind === "dropunreleased" ? qsTr("The commits since the last release change nothing in the files, so they can be removed – the addon then has nothing unreleased.")
       : kind === "rollback" ? qsTr("The files in %1 become as they were in this version. Nothing is committed – you see the change under Changes and save it with Push / Save version.").arg(name)
       : backend.useGithub ? qsTr("Folder, toc/lua, short AI rules (AGENTS.md) with details in docs/notes.md, git and a private GitHub repo – and the addon is added to the list.")
       : qsTr("Folder, toc/lua, short AI rules (AGENTS.md) with details in docs/notes.md, and git on this computer – and the addon is added to the list.")
    locked: phase === "running"

    function show(k, n, f) {
        kind = k;
        name = n || "";
        file = f || "";
        tocIdx = 0;
        after = null;
        html = "";
        phase = "";
        ok = false;
        fresh = false;
        part = "patch";
        slugAuto = true;
        suggesting = false;
        commitBox.checked = false;
        notesBox.checked = false;
        delBox.checked = false;
        msgField.text = "";
        draft.text = "";
        for (const f of [nameField, titleField, notesField, slugField, fileField, cfProject])
            f.text = "";
        addToc = true;
        addTocSet = false;
        pick = "";
        showAll = false;
        folders = null;
        base = "";
        baseField.text = "";
        optBox.checked = false;
        info = k === "push" ? JSON.parse(backend.pushInfo(n)) : k === "release" ? JSON.parse(backend.releaseInfo(n))
             : k === "tocadd" ? JSON.parse(backend.tocAddInfo(n, file))
             : k === "curseforge" ? JSON.parse(backend.curseforgeInfo(n)) : ({});
        open();
        if (k === "push") {
            commitBox.checked = info.commit;
            msgField.text = info.message;
            if (info.local) {
                statusText = info.tracked.length ? qsTr("Write what changed and press \"Show what happens\".") : qsTr("No changes to save.");
                statusColor = "#8B98AD";
                msgField.field.forceActiveFocus();
            } else
                makePlan();
        } else if (k === "release") {
            draft.text = info.draft;
            if (info.bump.current)   // already bumped but not tagged: that version, as it is
                part = "current";
            if (info.files.length === 0 || info.draft !== "" || (info.bump.current && !info.suggest))
                makePlan();
            if (info.note)
                statusText = info.note;
            if (info.suggest && backend.aiConnected)
                suggest();
        } else if (k === "tocadd" || k === "tocremove" || k === "replace" || k === "rename" || k === "rollback" || k === "dropunreleased" || k === "pull" || k === "zip" || k === "helper" || k === "helperremove") {
            makePlan();
        } else if (k === "adopt") {
            statusText = qsTr("Reading the AddOns folder …");
            statusColor = "#8B98AD";
            backend.adoptScan();
        } else if (k === "newfile") {
            fileField.text = file ? file + "/" : "";
            tocTimer.restart();
            statusText = qsTr("Write the file name and press \"Show what happens\".");
            statusColor = "#8B98AD";
            Qt.callLater(() => { fileField.field.forceActiveFocus(); fileField.field.cursorPosition = fileField.text.length; });
        } else {
            if (k === "newaddon")
                backend.baseScan();
            statusText = qsTr("Fill in and press \"Show what happens\".");
            statusColor = "#8B98AD";
            nameField.field.forceActiveFocus();
        }
    }
    function params() {
        if (kind === "push")
            return { "commit": commitBox.checked, "message": msgField.text };
        if (kind === "release")
            return { "part": part, "draft": draft.text };
        if (kind === "tocadd")
            return { "file": file, "toc": tocInfo ? tocInfo.toc : "", "after": after };
        if (kind === "tocremove")
            return { "file": file };
        if (kind === "replace" || kind === "rename")
            return JSON.parse(file || "{}");   // the file list's search, or F2 in the editor
        if (kind === "removeaddon")
            return { "deleteFiles": delBox.checked };
        if (kind === "rollback")
            return { "sha": file };
        if (kind === "curseforge")
            return { "project": cfProject.text };
        if (kind === "adopt")
            return { "folder": pick };
        if (kind === "newfile")
            return { "file": newPath(), "addToc": addToc, "toc": tocInfo ? tocInfo.toc : "", "after": after };
        return { "name": nameField.text, "title": titleField.text, "notes": notesField.text, "slug": slugField.text,
                 "notesFile": notesBox.checked, "buildsOn": base, "optional": optBox.checked };
    }
    function makePlan() {
        phase = "planning";
        fresh = false;
        statusText = qsTr("Working out the plan …");
        statusColor = "#8B98AD";
        token = backend.makePlan(kind, name, JSON.stringify(params()));
    }
    function choose(folder) {
        pick = folder;
        makePlan();
    }
    function stale() {
        if (phase === "running" || phase === "done" || !visible)
            return;
        fresh = false;
        if (html !== "") {
            statusText = qsTr("Changed – show it again before you run.");
            statusColor = "#E5A50A";
        }
    }
    // newfile: the path as it is saved (like tocedit.clean_rel)
    function newPath() {
        return fileField.text.trim().split(/[\\/]/).filter(x => x !== "" && x !== ".").join("/");
    }
    // newfile: the name changed – toc by the file extension (unless chosen by hand), the toc list is reread
    function fileEdited() {
        stale();
        if (!addTocSet)
            addToc = /\.(lua|xml)$/i.test(newPath());
        tocTimer.restart();
    }
    Timer {
        id: tocTimer
        interval: 250
        // only when there is a file name (not "UI/" while typing the folder)
        onTriggered: if (pp.kind === "newfile")
            pp.info = pp.newPath() && !/[\\/]\s*$/.test(fileField.text) ? JSON.parse(backend.tocAddInfo(pp.name, pp.newPath())) : ({})
    }
    function suggest() {
        suggesting = true;
        statusText = qsTr("%1 is writing a draft from the commits …").arg(backend.aiName);
        statusColor = "#8B98AD";
        backend.suggestChangelog(name);
    }

    Connections {
        target: backend
        function onPlanReady(t, data) {
            if (t !== pp.token)
                return;
            const d = JSON.parse(data);
            pp.html = d.html;
            pp.ok = d.ok;
            pp.fresh = true;
            pp.phase = "ready";
            pp.statusText = d.ok ? qsTr("Nothing has been done yet.") : qsTr("Cannot run – see STOP.");
            pp.statusColor = d.ok ? "#8B98AD" : accent.errorBright;
            preview.toTop();
        }
        function onPlanDone(t, data) {
            if (t !== pp.token)
                return;
            const d = JSON.parse(data);
            pp.html = d.html;
            pp.phase = "done";
            pp.statusText = d.ok ? qsTr("Done.") : qsTr("Failed – nothing more was done after the error.");
            pp.statusColor = d.ok ? "#4CB782" : accent.errorBright;
            backend.planFinished(data);
            if (d.ok && pp.kind === "release")
                backend.watchBuild(d.name);   // the upload on GitHub shows in the state until it is done
            if (d.ok && (pp.kind === "newaddon" || pp.kind === "adopt"))
                pp.openAddon(d.name);
            if (d.ok && pp.kind === "newfile") {   // the file exists: straight into the editor
                const path = pp.newPath();
                pp.close();
                pp.openFile(pp.name, path);
            }
        }
        function onBaseScanned(data) {
            pp.bases = JSON.parse(data);
        }
        function onAdoptScanned(data) {
            if (pp.kind !== "adopt" || !pp.visible)
                return;
            const d = JSON.parse(data);
            if (d.error) {
                pp.statusText = d.error;
                pp.statusColor = accent.errorBright;
                return;
            }
            pp.folders = d.folders;
            const own = d.folders.filter(f => f.own);
            pp.showAll = own.length === 0;
            if (own.length === 1)
                pp.choose(own[0].folder);
            else {
                pp.statusText = d.folders.length ? qsTr("Choose the addon.") : qsTr("Every addon in AddOns is already in the list.");
                pp.statusColor = "#8B98AD";
            }
        }
        function onSuggestDone(n, text, err) {
            if (n !== pp.name || pp.kind !== "release")
                return;
            pp.suggesting = false;
            if (err) {
                pp.statusText = backend.aiName + ": " + err;
                pp.statusColor = accent.errorBright;
                return;
            }
            draft.text = text;
            pp.stale();   // a plan shown before the draft came does not have the text
            pp.statusText = qsTr("Draft from %1 – change it freely, then \"Show what happens\".").arg(backend.aiName);
            pp.statusColor = "#8B98AD";
        }
    }

    component Label: Text {
        color: "#8B98AD"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.small
    }
    component Field: G.FlatField {
        v2: true
        v2Color: "#11161F"
        height: 40
        fontSize: 14
        onEdited: pp.stale()
    }

    Column {
        id: form
        width: parent.width
        spacing: 12

        // ── Push ──
        Column {
            visible: !!(pp.kind === "push" && pp.info.tracked && pp.info.tracked.length > 0)
            width: parent.width
            spacing: 10
            Label {
                width: parent.width
                wrapMode: Text.Wrap
                text: qsTr("Changed files: %1").arg(pp.info.tracked ? pp.info.tracked.slice(0, 12).join(", ") + (pp.info.tracked.length > 12 ? " …" : "") : "")
            }
            Row {
                visible: !pp.local
                spacing: 10
                G.CheckSquare {
                    id: commitBox
                    v2: true
                    size: 18
                    anchors.verticalCenter: parent.verticalCenter
                    onCheckedChanged: pp.stale()
                    MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: commitBox.checked = !commitBox.checked }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("Commit the %1 changed files first").arg(pp.info.tracked ? pp.info.tracked.length : 0)
                    color: "#E6ECF5"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                    MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: commitBox.checked = !commitBox.checked }
                }
            }
            Field {
                id: msgField
                width: parent.width
                visible: commitBox.checked
                hint: pp.local ? qsTr("What changed? (e.g. Moved the button to the minimap)") : qsTr("Commit message")
            }
        }

        // ── Release ──
        Column {
            visible: pp.kind === "release"
            width: parent.width
            spacing: 10
            Row {
                spacing: 8
                Label { anchors.verticalCenter: parent.verticalCenter; text: qsTr("Bump:"); rightPadding: 6 }
                Repeater {
                    model: (pp.info.bump && pp.info.bump.current ? ["current"] : []).concat(["patch", "minor", "major"])
                    Btn {
                        required property string modelData
                        implicitHeight: 34
                        soft: true
                        selected: pp.part === modelData
                        text: (modelData === "current" ? qsTr("as it is") : modelData) + (pp.info.bump ? "  " + pp.info.bump[modelData] : "")
                        onClicked: { pp.part = modelData; pp.stale(); }
                    }
                }
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    leftPadding: 10
                    text: pp.info.old ? qsTr("now %1").arg(pp.info.old) : ""
                    font.family: "IBM Plex Mono"
                }
            }
            Label {
                width: parent.width
                wrapMode: Text.Wrap
                text: pp.info.files && pp.info.files.length
                      ? qsTr("Changelog (%1) – one line per entry, e.g. \"fixed: …\" (added / changed / fixed). In the repo's language.").arg(pp.info.files.join(", "))
                      : qsTr("What changed – one line per entry, e.g. \"fixed: …\" (added / changed / fixed). There is no changelog file, so it goes into the release commit, and the workflow puts it on CurseForge with the other commits since the last version. Empty = only the commits.")
            }
            Rectangle {
                width: parent.width
                height: 120
                radius: 6
                color: "#0C1017"
                border.width: 1
                border.color: draft.activeFocus ? "#2A3445" : "#1B2331"
                Flickable {
                    id: draftFlick
                    anchors { fill: parent; margins: 12; leftMargin: 14 }
                    contentHeight: draft.height
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    G.FastWheel { flick: draftFlick }
                    TextEdit {
                        id: draft
                        width: draftFlick.width
                        wrapMode: TextEdit.Wrap
                        selectByMouse: true
                        color: "#E6ECF5"
                        selectionColor: accent.color
                        font.family: "IBM Plex Mono"
                        font.pixelSize: G.Type.small
                        onTextChanged: if (activeFocus) pp.stale()
                    }
                    Text {
                        visible: draft.text === "" && !draft.activeFocus
                        text: "fixed: …\nadded: …\nchanged: …"
                        color: "#5C6880"
                        font.family: "IBM Plex Mono"
                        font.pixelSize: G.Type.small
                    }
                }
            }
            Btn {
                visible: backend.aiConnected
                implicitHeight: 34
                soft: true
                enabledState: !pp.suggesting && pp.phase !== "running"
                text: pp.suggesting ? qsTr("%1 is writing …").arg(backend.aiName) : qsTr("Suggest with %1").arg(backend.aiName)
                onClicked: pp.suggest()
            }
        }

        // ── New file: the path and whether it goes into the toc ──
        Column {
            visible: pp.kind === "newfile"
            width: parent.width
            spacing: 10
            Field {
                id: fileField
                width: parent.width
                hint: qsTr("e.g. UI/Panel.lua – a folder that does not exist is created")
                onEdited: pp.fileEdited()
                onAccepted: pp.makePlan()
            }
            Item {   // the whole row is clickable (the box only shows the state)
                width: tocRow.width
                height: tocRow.height
                Row {
                    id: tocRow
                    spacing: 10
                    G.CheckSquare {
                        v2: true
                        size: 18
                        checked: pp.addToc
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Add to the toc (the game loads the file)")
                        color: "#E6ECF5"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.small
                    }
                }
                MouseArea {
                    anchors { fill: parent; margins: -4 }
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { pp.addToc = !pp.addToc; pp.addTocSet = true; pp.stale(); tocTimer.restart(); }
                }
            }
        }

        // ── Add to toc: which toc file and where in the load order (click = the plan shows at once) ──
        Column {
            visible: pp.tocForm && !!pp.tocInfo
            width: parent.width
            spacing: 10
            Row {
                visible: !!(pp.info.tocs && pp.info.tocs.length > 1)
                spacing: 8
                Label { anchors.verticalCenter: parent.verticalCenter; text: qsTr("Toc file:"); rightPadding: 6 }
                Repeater {
                    model: pp.info.tocs || []
                    Btn {
                        required property var modelData
                        required property int index
                        implicitHeight: 34
                        soft: true
                        selected: pp.tocIdx === index
                        text: modelData.toc
                        onClicked: { pp.tocIdx = index; pp.after = null; pp.makePlan(); }
                    }
                }
            }
            Label {
                width: parent.width
                wrapMode: Text.Wrap
                text: qsTr("Where in %1? Click the file it should come after – the files above are loaded first.").arg(pp.tocInfo ? pp.tocInfo.toc : "")
            }
            Rectangle {
                width: parent.width
                height: Math.min(200, orderList.contentHeight + 12)
                radius: 6
                color: "#0C1017"
                border.width: 1
                border.color: "#1B2331"
                ListView {
                    id: orderList
                    anchors { fill: parent; margins: 6 }
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    G.FastWheel { flick: orderList }
                    // first, then the file lines; the new line shows where it ends up
                    readonly property var lastIndex: pp.tocInfo && pp.tocInfo.entries.length ? pp.tocInfo.entries[pp.tocInfo.entries.length - 1].index : null
                    readonly property var chosen: pp.after === null ? lastIndex : pp.after
                    model: pp.tocInfo ? [{ "index": -1, "text": qsTr("(first)") }].concat(pp.tocInfo.entries) : []
                    delegate: Column {
                        id: od
                        required property var modelData
                        width: orderList.width - 10
                        readonly property bool here: orderList.chosen === modelData.index || (orderList.chosen === null && modelData.index === -1)
                        Rectangle {
                            width: parent.width
                            height: 26
                            radius: 4
                            color: odArea.containsMouse ? "#131A25" : "transparent"
                            Text {
                                anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                                text: od.modelData.text
                                color: od.modelData.index < 0 ? "#7D899C" : "#C9D2DE"
                                font.family: od.modelData.index < 0 ? "IBM Plex Sans" : "IBM Plex Mono"
                                font.pixelSize: G.Type.meta + 1
                            }
                            MouseArea {
                                id: odArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: { pp.after = od.modelData.index; pp.makePlan(); }
                            }
                        }
                        // the new line, where it ends up
                        Rectangle {
                            visible: od.here
                            width: parent.width
                            height: visible ? 26 : 0
                            radius: 4
                            color: Qt.rgba(accent.color.r, accent.color.g, accent.color.b, 0.22)
                            Rectangle { width: 3; height: parent.height; radius: 1.5; color: accent.color }
                            Text {
                                anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                                text: "+ " + (pp.tocInfo ? pp.tocInfo.line : "")
                                color: "#E6ECF5"
                                font.family: "IBM Plex Mono"
                                font.pixelSize: G.Type.meta + 1
                            }
                        }
                    }
                    onModelChanged: Qt.callLater(positionViewAtEnd)
                }
            }
        }
        Label {
            visible: pp.tocForm && !!pp.info.error
            width: parent.width
            wrapMode: Text.Wrap
            text: pp.info.error || ""
            color: accent.errorBright
        }

        // ── CurseForge-guiden ──
        Column {
            visible: pp.kind === "curseforge"
            width: parent.width
            spacing: 8
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                textFormat: Text.StyledText
                onLinkActivated: (url) => Qt.openUrlExternally(url)
                text: qsTr("<b>1.</b> Create the project on <a href=\"https://www.curseforge.com/\">CurseForge</a> (Create a project → World of Warcraft → Addons). When it is created, the <b>Project ID</b> is on the project's page under About.")
                      + "<br>" + qsTr("<b>2.</b> Create an API token: CurseForge for Authors → your avatar → <b>API tokens</b> → Generate. Copy it.")
                      + "<br>" + qsTr("<b>3.</b> Add the token yourself on GitHub as a new secret (button below): name <b>%1</b>, paste the token as the value, Add secret. GoblinAddon never sees the token – it only checks that the name is there.").arg(pp.info.secret || "CF_API_KEY")
                linkColor: accent.color
                color: "#B7C1D0"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
                lineHeight: 1.25
            }
            Row {
                spacing: 8
                Btn {
                    soft: true
                    text: qsTr("Open GitHub")
                    enabled: !!pp.info.url
                    onClicked: Qt.openUrlExternally(pp.info.url)
                }
                Btn {
                    soft: true
                    text: qsTr("Copy the name %1").arg(pp.info.secret || "CF_API_KEY")
                    onClicked: backend.copyText(pp.info.secret || "CF_API_KEY")
                }
            }
            Grid {
                columns: 2
                columnSpacing: 14
                rowSpacing: 8
                width: parent.width
                Label { height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("Project ID") }
                Field { id: cfProject; width: form.width - 120; hint: qsTr("e.g. 1234567") }
            }
        }

        // ── Remove addon ──
        Row {
            visible: pp.kind === "removeaddon"
            spacing: 10
            width: parent.width
            G.CheckSquare {
                id: delBox
                v2: true
                size: 18
                y: 1
                onCheckedChanged: pp.stale()
                MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: delBox.checked = !delBox.checked }
            }
            Column {
                width: parent.width - 28
                spacing: 2
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: qsTr("Also delete the files on this computer")
                    color: "#E6ECF5"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                    MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: delBox.checked = !delBox.checked }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: qsTr("The addon's folder in AddOns (the game stops loading it), its git history and the chat. Unticked, only the list changes and everything stays on disk.")
                    color: "#5C6880"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
            }
        }

        // ── New addon | Add one you already have (adopt.py) ──
        Row {
            visible: pp.kind === "newaddon" || pp.kind === "adopt"
            spacing: 6
            Btn {
                selected: pp.kind === "newaddon"
                text: qsTr("New addon")
                onClicked: if (pp.kind !== "newaddon" && !pp.locked) pp.show("newaddon", "")
            }
            Btn {
                selected: pp.kind === "adopt"
                text: qsTr("One I already have")
                onClicked: if (pp.kind !== "adopt" && !pp.locked) pp.show("adopt", "")
            }
        }
        Column {
            id: adoptBox
            visible: pp.kind === "adopt"
            width: parent.width
            spacing: 2
            readonly property var rows: pp.folders ? pp.folders.filter(f => f.own || pp.showAll) : []
            Flickable {
                id: adoptList
                width: parent.width
                height: Math.min(contentHeight, 230)
                contentHeight: adoptCol.height
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                G.FastWheel { flick: adoptList }
                Column {
                    id: adoptCol
                    width: adoptList.width
                    spacing: 2
                    Repeater {
                        model: adoptBox.rows
                        delegate: Rectangle {
                            required property var modelData
                            width: adoptCol.width
                            height: 44
                            radius: 6
                            color: pp.pick === modelData.folder ? "#1D2533" : rowArea.containsMouse ? "#161C27" : "transparent"
                            Column {
                                anchors { left: parent.left; leftMargin: 10; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                                spacing: 1
                                Text {
                                    width: parent.width
                                    elide: Text.ElideRight
                                    text: modelData.folder + (modelData.title !== modelData.folder ? "  <font color='#566173'>" + modelData.title + "</font>" : "")
                                    textFormat: Text.StyledText
                                    color: "#E6ECF5"
                                    font.family: "IBM Plex Sans"
                                    font.pixelSize: G.Type.small
                                }
                                Text {
                                    visible: text !== ""
                                    width: parent.width
                                    elide: Text.ElideRight
                                    text: [modelData.author ? qsTr("by %1").arg(modelData.author) : "",
                                           modelData.repo ? modelData.repo : modelData.git ? qsTr("git, not on GitHub") : "",
                                           modelData.downloaded ? qsTr("downloaded from CurseForge/Wago") : ""].filter(x => x).join("  ·  ")
                                    color: "#5C6880"
                                    font.family: "IBM Plex Sans"
                                    font.pixelSize: G.Type.small
                                }
                            }
                            MouseArea {
                                id: rowArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                enabled: !pp.locked
                                onClicked: pp.choose(parent.modelData.folder)
                            }
                        }
                    }
                }
            }
            Btn {
                visible: !!pp.folders && !pp.showAll && pp.folders.some(f => !f.own)
                text: qsTr("Show the other addons in AddOns (%1)").arg(pp.folders ? pp.folders.filter(f => !f.own).length : 0)
                onClicked: pp.showAll = true
            }
        }

        // ── New addon ──
        Grid {
            visible: pp.kind === "newaddon"
            columns: 2
            columnSpacing: 14
            rowSpacing: 8
            width: parent.width
            Label { height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("Name") }
            Field {
                id: nameField
                width: form.width - 120
                hint: qsTr("e.g. MyAddon – the folder, the toc file and SavedVariables")
                onEdited: { if (pp.slugAuto) slugField.text = backend.defaultSlug(text); pp.stale(); }
            }
            Label { height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("Title") }
            Field { id: titleField; width: form.width - 120; hint: qsTr("The name in the game's addon list (empty = same as above)") }
            Label { height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("Description") }
            Field { id: notesField; width: form.width - 120; hint: qsTr("One line about what it does (toc Notes and GitHub description)") }
            Label { visible: backend.useGithub; height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("GitHub repo") }
            Field {
                id: slugField
                visible: backend.useGithub
                width: form.width - 120
                hint: qsTr("e.g. myaddon")
                onEdited: { pp.slugAuto = text === ""; pp.stale(); }
            }
            Label { height: 40; verticalAlignment: Text.AlignVCenter; text: qsTr("Builds on") }
            Field {
                id: baseField
                width: form.width - 120
                hint: qsTr("Optional: an installed addon yours adds to (e.g. Details) – it is never changed")
                onEdited: {
                    const t = text.trim();
                    pp.base = pp.bases.some(b => b.folder === t) ? t : "";
                    pp.stale();
                }
            }
        }
        // ── Builds on … (basedon.py): an add-on to someone else's addon ──
        Column {
            id: baseBox
            visible: pp.kind === "newaddon" && (hits.length > 0 || pp.base !== "")
            width: parent.width
            spacing: 6
            readonly property var hits: {
                const q = baseField.text.trim().toLowerCase();
                if (!q || pp.base === baseField.text.trim()) return [];
                return pp.bases.filter(b => b.folder.toLowerCase().indexOf(q) >= 0 || b.title.toLowerCase().indexOf(q) >= 0).slice(0, 6);
            }
            Repeater {
                model: baseBox.hits
                delegate: Rectangle {
                    required property var modelData
                    x: baseField.x
                    width: baseField.width
                    height: 30
                    radius: 6
                    color: hitArea.containsMouse ? "#161C27" : "transparent"
                    Text {
                        anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                        text: modelData.folder + (modelData.title !== modelData.folder ? "  <font color='#566173'>" + modelData.title + "</font>" : "")
                        textFormat: Text.StyledText
                        color: "#E6ECF5"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.small
                    }
                    MouseArea {
                        id: hitArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { baseField.text = parent.modelData.folder; pp.base = parent.modelData.folder; pp.stale(); }
                    }
                }
            }
            Row {
                visible: pp.base !== ""
                x: baseField.x
                spacing: 10
                G.CheckSquare {
                    id: optBox
                    v2: true
                    size: 18
                    y: 1
                    onCheckedChanged: pp.stale()
                    MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: optBox.checked = !optBox.checked }
                }
                Text {
                    width: form.width - 150
                    wrapMode: Text.Wrap
                    text: qsTr("Works without %1 too (OptionalDeps instead of Dependencies)").arg(pp.base)
                    color: "#B7C1D0"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: optBox.checked = !optBox.checked }
                }
            }
        }
        Row {
            visible: pp.kind === "newaddon"
            spacing: 10
            width: parent.width
            G.CheckSquare {
                id: notesBox
                v2: true
                size: 18
                y: 1
                onCheckedChanged: pp.stale()
                MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: notesBox.checked = !notesBox.checked }
            }
            Column {
                width: parent.width - 28
                spacing: 2
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: qsTr("Keep a local note for the AI (latest-added.txt)")
                    color: "#E6ECF5"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                    MouseArea { anchors { fill: parent; margins: -4 } cursorShape: Qt.PointingHandCursor; onClicked: notesBox.checked = !notesBox.checked }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: qsTr("Why: the AI forgets everything when you start a new chat. With this file it writes down what you are working on and what is next, and reads it in the next chat, so you can pick up where you left off. The file stays on your computer – it is kept out of git and never uploaded. Leave it unticked and nothing is added.")
                    color: "#5C6880"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
            }
        }
        Label {
            visible: pp.kind === "newaddon"
            width: parent.width
            wrapMode: Text.Wrap
            text: backend.useGithub ? qsTr("The repo is private. CurseForge releases can be set up later with the CurseForge button.")
                : qsTr("Without GitHub: the versions are saved with git on this computer. GitHub can be connected later in Settings.")
            color: "#5C6880"
        }
    }

    RichView {
        id: preview
        anchors { top: form.bottom; topMargin: form.height > 0 ? 16 : 0; left: parent.left; right: parent.right; bottom: parent.bottom }
        html: pp.html !== "" ? pp.html
            : "<span style='color:#5C6880'>" + qsTr("Here you see exactly what will be done – nothing happens until you press the button.") + "</span>"
    }

    buttons: [
        Btn {
            soft: true
            implicitHeight: 36
            visible: pp.kind === "zip" && pp.phase === "done"
            text: qsTr("Open the folder")
            onClicked: backend.openZipFolder()
        },
        Btn {
            soft: true
            implicitHeight: 36
            visible: pp.phase !== "done"
            enabledState: pp.phase !== "running" && pp.phase !== "planning"
            text: qsTr("Show what happens")
            onClicked: pp.makePlan()
        },
        Btn {
            primary: true
            implicitHeight: 36
            enabledState: pp.phase === "done" || (pp.fresh && pp.ok && pp.phase === "ready")
            text: pp.phase === "done" ? qsTr("Close") : pp.phase === "running" ? qsTr("Running …")
                : pp.local ? qsTr("Save version") : pp.kind === "push" ? qsTr("Push") : pp.kind === "release" ? qsTr("Release – the tag uploads to CurseForge")
                : pp.kind === "tocadd" ? qsTr("Add to the toc") : pp.kind === "tocremove" ? qsTr("Remove from the toc")
                : pp.kind === "newfile" ? qsTr("Create the file")
                : pp.kind === "replace" ? qsTr("Replace")
                : pp.kind === "rename" ? qsTr("Rename")
                : pp.kind === "rollback" ? qsTr("Go back to this version")
                : pp.kind === "dropunreleased" ? qsTr("Remove the commits")
                : pp.kind === "pull" ? qsTr("Pull")
                : pp.kind === "curseforge" ? qsTr("Set up CurseForge")
                : pp.kind === "adopt" ? qsTr("Add to the list")
                : pp.kind === "zip" ? qsTr("Make the zip")
                : pp.kind === "helper" ? qsTr("Install the helper") : pp.kind === "helperremove" ? qsTr("Remove the helper")
                : pp.kind === "removeaddon" ? (delBox.checked ? qsTr("Remove and delete the files") : qsTr("Remove from the list"))
                : backend.useGithub ? qsTr("Create the addon and the private repo") : qsTr("Create the addon")
            onClicked: {
                if (pp.phase === "done") {
                    pp.close();
                    return;
                }
                pp.phase = "running";
                pp.statusText = qsTr("Running …");
                pp.statusColor = accent.text;
                backend.runPlan(pp.token);
            }
        }
    ]
}
