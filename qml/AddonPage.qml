// The addon page (variant B, Dec 2026): the heading with Push/Release, the state in one sentence (only when something deviates), and
// the tabs Chat (Claude, one session per addon and program start; older ones under History), Files (FileList), Commits (the latest, with
// unreleased/not pushed marked) and Changes (the three latest commits with diff). No frames, calm.
// The mode (backend.workMode, one choice for the whole window): "Create with AI" = Chat first (as above; Files to open and
// change things yourself); "Code yourself" = the Editor tab (the file list as a narrow column + the editor), Commits, Changes – with AI
// connected (backend.aiConnected) the chat is to the right of the editor, without AI there is no chat.
import QtQuick
import "Goblin" as G
import "status.js" as S
import "rows.js" as Rows

Item {
    id: page
    property var addon: null
    property var chat: []
    property var attachments: []   // pictures pasted into the chat input (gcpanel/paste.py): [{path, url, name}]
    property bool running: false
    property string interfaceNo
    property string icon
    property string tab: backend.workMode === "code" ? "files" : "chat"   // chat | files (Files/Editor) | commits | diff
    readonly property bool coding: backend.workMode === "code"   // Code yourself: the editor is the main view
    readonly property bool canSideChat: coding && backend.aiConnected   // Code yourself with AI: the chat can be shown beside the editor
    readonly property bool sideChat: canSideChat && backend.sideChatOpen   // … and is expanded
    function showSideChat() { if (canSideChat && !backend.sideChatOpen) backend.setSideChatOpen(true); }
    // Create with AI: what the AI changes, beside the chat (ChangesPanel). No room for both: the panel instead of the chat
    // Hidden until the AI starts working in the addon (Main calls aiStarted) or the button is pressed. Opened by the AI run it goes
    // away by itself when nothing is left to show (only a question, or pushed). Per addon, not saved.
    property var changesShown: ({})   // addon → "auto" (opened by a run) | "user" (the button)
    readonly property bool changesOpen: !coding && tab === "chat" && !!changesShown[name]
    function showChanges(n, how) { const m = Object.assign({}, changesShown); m[n] = how; changesShown = m; }   // how "" = hide
    function aiStarted(n) { if (!changesShown[n]) showChanges(n, "auto"); }
    Timer {   // a moment after the last reading, so that what the AI wrote last is counted
        id: changesCalm
        interval: 1500
        onTriggered: if (page.changesShown[page.name] === "auto" && !page.running && changesPanel.last !== ""
                         && !changesPanel.error && changesPanel.files === 0) page.showChanges(page.name, "")
    }
    onRunningChanged: changesCalm.restart()
    readonly property bool changesOnly: changesOpen && body.width < 700
    property bool viewing: false     // the Files tab shows a file (FileView) instead of the list
    readonly property bool unsaved: Object.keys(fileView.unsaved).length > 0   // something in the editor is not saved (Main asks on close)
    signal closeWindow()             // after Save/Throw away when the window was about to close
    signal action(string what)      // push | pull | release | history
    signal note(string text)

    readonly property bool moving: typeof look !== "undefined" && !!look && look.motion === true
    readonly property string name: addon ? addon.name : ""
    readonly property var items: S.items(addon, interfaceNo)
    readonly property var sinceSet: addon && addon.sinceTag ? addon.sinceTag.map(c => c[0]) : []
    readonly property var unpushedSet: addon && addon.unpushed ? addon.unpushed.map(c => c[0]) : []
    // the Lua errors from the game (BugSack or the helper addon, backend.bugs): newest first
    readonly property var bugList: (JSON.parse(backend.bugs))[name] || []
    // the debug log (GoblinAddon_Log in the helper addon, backend.logs): newest first
    readonly property var logList: (JSON.parse(backend.logs))[name] || []
    property bool logAll: false
    // what always applies but is nothing to act on
    readonly property var extras: {
        const l = [];
        if (!addon || !addon.loaded) return l;
        if (addon.seasonal && addon.seasonal.length) l.push(qsTr("At season change, check: %1").arg(addon.seasonal.join(", ")));
        if (addon.release && addon.noRelease && addon.sinceTag && addon.sinceTag.length)
            l.push(addon.sinceTag.length === 1 ? qsTr("1 commit since %1 needs no release.").arg(addon.tag)
                                               : qsTr("%1 commits since %2 need no release.").arg(addon.sinceTag.length).arg(addon.tag));
        if (!addon.repo) l.push(qsTr("Only on this computer – no GitHub."));
        else if (!addon.release) l.push(qsTr("GitHub only – no release workflow."));
        return l;
    }

    Item {
        id: body
        anchors { fill: parent; leftMargin: 32; rightMargin: 32; topMargin: 22; bottomMargin: 18 }

        // ── rubriken ──
        AddonIcon {
            id: bigIcon
            side: 40
            name: page.name
            source: page.icon
        }
        Column {
            anchors { left: bigIcon.right; leftMargin: 14; right: headBtns.left; rightMargin: 16; verticalCenter: bigIcon.verticalCenter }
            spacing: 1
            Text {
                width: parent.width
                elide: Text.ElideRight
                text: page.name
                color: "#E6ECF5"
                font.family: "Chakra Petch"
                font.weight: Font.DemiBold
                font.pixelSize: 22
            }
            Text {
                width: parent.width
                elide: Text.ElideRight
                text: !page.addon || !page.addon.loaded ? qsTr("reading …")
                    : "v" + (page.addon.version || "?") + (page.addon.release && page.addon.tag ? "  ·  " + qsTr("tag %1").arg(page.addon.tag) : "")
                      + (page.addon.repo ? "  ·  " + page.addon.repo : "")
                color: "#7D899C"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta + 1
            }
        }
        Row {
            id: headBtns
            anchors { right: parent.right; verticalCenter: bigIcon.verticalCenter }
            spacing: 6
            Btn {   // the upload on GitHub failed: the log (package.build_status)
                visible: !!(page.addon && page.addon.build && page.addon.build.state === "failed")
                text: qsTr("Upload log")
                onClicked: backend.openUrl(page.addon.build.url)
            }
            Btn {   // what the players get, as a zip (package.zip_plan)
                visible: !!(page.addon && page.addon.loaded)
                text: qsTr("Zip …")
                onClicked: page.action("zip")
            }
            Btn {
                visible: !!(page.addon && page.addon.luacheck)
                text: "luacheck " + page.addon.luacheck
                onClicked: page.action("lint")
            }
            Btn {   // GitHub → this computer: shows what differs first (pull.plan)
                readonly property int behind: page.addon && page.addon.behind ? page.addon.behind : 0
                visible: !!(page.addon && page.addon.loaded && page.addon.repo)
                text: behind ? qsTr("Pull %1 …").arg(behind) : qsTr("Pull …")
                primary: behind > 0
                onClicked: page.action("pull")
            }
            Btn {
                readonly property bool local: !!(page.addon && page.addon.loaded && !page.addon.repo)
                text: local ? qsTr("Save version") : qsTr("Push")
                primary: local ? !!(page.addon.tracked && page.addon.tracked.length) || page.addon.untracked > 0
                       : page.unpushedSet.length > 0 && !(page.addon && page.addon.release && page.sinceSet.length)
                onClicked: page.action("push")
            }
            Btn {   // the CurseForge guide: repo on GitHub but no release yet
                visible: !!(page.addon && page.addon.loaded && page.addon.repo && !page.addon.release)
                text: qsTr("CurseForge …")
                onClicked: page.action("curseforge")
            }
            Btn {
                visible: !!(page.addon && page.addon.release)
                text: qsTr("Release …")
                primary: page.sinceSet.length > 0
                onClicked: page.action("release")
            }
        }

        // ── the state: a box when something deviates, otherwise only the quiet lines ──
        Rectangle {
            id: banner
            anchors { top: bigIcon.bottom; topMargin: 16; left: parent.left; right: parent.right }
            height: page.items.length || page.extras.length || page.logList.length ? bannerCol.height + (page.items.length ? 20 : 4) : 0
            visible: height > 0
            radius: 6
            color: page.items.length ? "#11161F" : "transparent"
            Column {
                id: bannerCol
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: page.items.length ? 14 : 0; rightMargin: 14 }
                spacing: 5
                Repeater {
                    model: page.items
                    delegate: Item {
                        required property var modelData
                        width: bannerCol.width
                        height: lineText.implicitHeight
                        Rectangle { y: 6; width: 7; height: 7; radius: 3.5; color: S.color(modelData[2], accent) }
                        Text {
                            id: lineText
                            x: 17
                            width: parent.width - x - (dropLink.visible ? dropLink.width + 16 : 0) - (quietLink.visible ? quietLink.width + 16 : 0)
                            wrapMode: Text.Wrap
                            text: modelData[1]
                            color: "#D9E0EA"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                        // unreleased commits that change nothing (a test + its revert): can be removed
                        Text {
                            id: dropLink
                            visible: modelData[2] === "release" && !!page.addon && !!page.addon.sameAsTag
                            anchors.right: parent.right
                            text: qsTr("They change nothing – remove them …")
                            color: dropArea.containsMouse ? accent.color : "#8B98AD"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                            MouseArea {
                                id: dropArea
                                anchors { fill: parent; margins: -4 }
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.action("dropunreleased")
                            }
                        }
                        // unreleased commits that are nothing for the players (e.g. lint comments): quiet until the next commit
                        Text {
                            id: quietLink
                            visible: modelData[2] === "release" && !!page.addon && !page.addon.sameAsTag && !!(page.addon.sinceTag && page.addon.sinceTag.length)
                            anchors.right: parent.right
                            text: qsTr("No release needed")
                            color: quietArea.containsMouse ? accent.color : "#8B98AD"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                            MouseArea {
                                id: quietArea
                                anchors { fill: parent; margins: -4 }
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: { backend.setNoRelease(page.name, true); page.note(qsTr("No release needed – a new commit brings the warning back.")); }
                            }
                        }
                    }
                }
                // add-on: the original has been updated (basedon.py) – check with the AI or mark as checked
                Row {
                    visible: !!(page.addon && page.addon.base && page.addon.base.changed)
                    x: 17
                    spacing: 8
                    topPadding: 4
                    Btn {
                        visible: !page.coding || backend.aiConnected
                        primary: true
                        enabledState: !page.running
                        text: qsTr("Ask %1 to check it").arg(backend.aiName)
                        onClicked: { backend.baseCheck(page.name); if (page.canSideChat) page.showSideChat(); else page.tab = "chat"; }
                    }
                    Btn {
                        text: qsTr("Mark as checked")
                        onClicked: backend.baseSeen(page.name)
                    }
                }
                // the errors from the game: the three latest, and what can be done
                Column {
                    visible: page.bugList.length > 0
                    x: 17
                    width: bannerCol.width - x
                    spacing: 4
                    Repeater {
                        model: page.bugList.slice(0, 3)
                        delegate: Text {
                            required property var modelData
                            width: parent.width
                            elide: Text.ElideRight
                            text: modelData.message.split("\n")[0] + (modelData.count > 1 ? "  (×" + modelData.count + ")" : "")
                            color: "#9AA6B8"
                            font.family: "IBM Plex Mono"
                            font.pixelSize: G.Type.meta
                        }
                    }
                    Row {
                        spacing: 8
                        topPadding: 4
                        Btn {
                            visible: !page.coding || backend.aiConnected   // Code yourself without AI: no AI to ask
                            primary: true
                            enabledState: !page.running
                            text: qsTr("Ask %1 to look at it").arg(backend.aiName)
                            onClicked: { backend.bugsAsk(page.name); if (page.canSideChat) page.showSideChat(); else page.tab = "chat"; }
                        }
                        Btn {   // no AI needed to clear them: the errors there now are hidden, new ones show again
                            text: qsTr("Fixed")
                            onClicked: { backend.bugsDismiss(page.name); page.note(qsTr("Marked as fixed. If the error comes back after /reload, it shows again.")); }
                        }
                    }
                }
                // the debug log: quiet (it is not an error), the latest lines and what can be done
                Column {
                    visible: page.logList.length > 0
                    x: page.items.length ? 17 : 0
                    width: bannerCol.width - x
                    spacing: 3
                    Text {
                        text: page.logList.length === 1 ? qsTr("Debug log · 1 line") : qsTr("Debug log · %1 lines").arg(page.logList.length)
                        color: "#8B98AD"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.meta + 1
                    }
                    Repeater {
                        model: page.logList.slice(0, page.logAll ? 50 : 5)
                        delegate: Text {
                            required property var modelData
                            width: parent.width
                            elide: Text.ElideRight
                            text: new Date(modelData.time * 1000).toLocaleTimeString(Qt.locale(), "HH:mm:ss") + "  "
                                  + (modelData.file ? modelData.file.split("/").pop() + ":" + modelData.line + "  " : "") + modelData.text
                            color: "#9AA6B8"
                            font.family: "IBM Plex Mono"
                            font.pixelSize: G.Type.meta
                        }
                    }
                    Row {
                        spacing: 8
                        topPadding: 4
                        Btn {
                            visible: !page.coding || backend.aiConnected
                            enabledState: !page.running
                            text: qsTr("Ask %1 to look at it").arg(backend.aiName)
                            onClicked: { backend.logAsk(page.name); if (page.canSideChat) page.showSideChat(); else page.tab = "chat"; }
                        }
                        Btn {
                            visible: page.logList.length > 5
                            text: page.logAll ? qsTr("Show fewer") : qsTr("Show all")
                            onClicked: page.logAll = !page.logAll
                        }
                        Btn {
                            text: qsTr("Clear")
                            onClicked: { backend.logClear(page.name); page.logAll = false; page.note(qsTr("Cleared. New lines from the game show up after /reload.")); }
                        }
                    }
                }
                Repeater {
                    model: page.extras
                    delegate: Text {
                        required property string modelData
                        x: page.items.length ? 17 : 0
                        width: bannerCol.width - x
                        wrapMode: Text.Wrap
                        text: modelData
                        color: "#566173"
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.meta + 1
                    }
                }
                Text {
                    visible: !!(page.addon && page.addon.release && page.addon.noRelease && page.addon.sinceTag && page.addon.sinceTag.length)
                    x: page.items.length ? 17 : 0
                    text: qsTr("Undo – it needs a release after all")
                    color: undoQuiet.containsMouse ? accent.color : "#566173"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                    MouseArea {
                        id: undoQuiet
                        anchors { fill: parent; margins: -4 }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: backend.setNoRelease(page.name, false)
                    }
                }
            }
        }

        // ── flikarna ──
        Item {
            id: tabs
            anchors { top: banner.bottom; topMargin: banner.visible ? 12 : 16; left: parent.left; right: parent.right }
            // narrow window: the options to the right do not fit beside the tabs and get a line of their own
            readonly property bool wrapped: options.visible && tabRow.width + 24 + options.width + besideBtn > width
            readonly property real besideBtn: changesBtn.visible ? changesBtn.width + 4 : 0
            height: wrapped ? 80 : 40
            Rectangle { y: 39; width: parent.width; height: 1; color: "#161D29" }
            Row {
                id: tabRow
                height: 40
                spacing: 24
                Repeater {
                    readonly property string dot: page.unsaved && fileView.dirtyIn(page.name).length ? " ●" : ""
                    model: page.coding
                           ? [["files", qsTr("Editor") + dot], ["commits", qsTr("Commits")], ["diff", qsTr("Changes")]]
                           : [["chat", qsTr("Chat")], ["files", qsTr("Files") + dot], ["commits", qsTr("Commits")], ["diff", qsTr("Changes")]]
                    delegate: Item {
                        required property var modelData
                        readonly property bool on: page.tab === modelData[0]
                        width: tabText.implicitWidth
                        height: parent.height
                        Text {
                            id: tabText
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData[1]
                            color: parent.on ? "#E6ECF5" : tabArea.containsMouse ? "#C9D2DE" : "#7D899C"
                            font.family: "IBM Plex Sans"
                            font.weight: parent.on ? Font.Medium : Font.Normal
                            font.pixelSize: G.Type.small + 1
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; color: accent.color; visible: parent.on }
                        MouseArea { id: tabArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.tab = modelData[0] }
                    }
                }
            }
            Btn {   // Create with AI: the code changes beside the chat (always on the tabs' line)
                id: changesBtn
                visible: page.tab === "chat" && !page.coding
                anchors.right: parent.right
                y: Math.round((40 - height) / 2) - 1
                text: page.changesOpen ? qsTr("Hide changes") + "  ›" : "‹  " + qsTr("Show changes")
                onClicked: page.showChanges(page.name, page.changesOpen ? "" : "user")
            }
            // the chat's options to the right of the tabs
            Row {
                id: options
                visible: (page.tab === "chat" && !page.coding) || (page.tab === "files" && page.sideChat)
                anchors { right: parent.right; rightMargin: tabs.wrapped ? 0 : tabs.besideBtn }
                y: (tabs.wrapped ? 44 : 0) + Math.round((40 - height) / 2) - 1
                spacing: 4
                AiPicker { id: aiPicker; overlay: page; anchors.verticalCenter: parent.verticalCenter }
                Btn { text: qsTr("History"); onClicked: page.action("history") }
                Btn {   // Code yourself: collapse the chat so the editor gets the space
                    visible: page.sideChat
                    text: qsTr("Hide chat") + "  ›"
                    onClicked: backend.setSideChatOpen(false)
                }
            }
            Btn {   // Code yourself with the chat collapsed: expand it
                visible: page.tab === "files" && page.canSideChat && !page.sideChat
                anchors { right: parent.right; verticalCenter: parent.verticalCenter; verticalCenterOffset: -1 }
                text: "‹  " + (page.running ? qsTr("Chat (working …)") : qsTr("Chat"))
                onClicked: backend.setSideChatOpen(true)
            }
        }

        // ── Chat: its own framed area (the user 18 Dec – set the chat apart from the rest), the input field at the bottom of the frame ──
        Rectangle {
            id: chatArea
            visible: (page.tab === "chat" && !page.coding && !page.changesOnly) || (page.tab === "files" && page.sideChat)
            // Code yourself with AI: a column to the right of the editor
            anchors { top: tabs.bottom; topMargin: 14; right: parent.right; bottom: parent.bottom
                      rightMargin: page.changesOpen && !page.changesOnly ? changesPanel.width + 12 : 0 }
            width: page.sideChat ? Math.max(280, Math.min(420, parent.width * 0.3)) : parent.width - anchors.rightMargin
            radius: 4   // small: the input field's square corners must not stick out
            color: "#0C1017"
            border.width: 1
            border.color: field.field.activeFocus ? "#2A3445" : "#1B2331"
            clip: true
            ListView {
                id: list
                anchors { top: parent.top; left: parent.left; right: parent.right; bottom: workRow.top; leftMargin: 18; rightMargin: 6; topMargin: 1 }
                rightMargin: 14
                topMargin: 16
                bottomMargin: 8
                clip: true
                spacing: 10
                boundsBehavior: Flickable.StopAtBounds
                model: ListModel { id: chatRows }
                // Stays at the bottom while you are there, also when a line grows after it came (rich text is laid
                // out late, the "working" line goes) – once was not enough and the last reply ended a bit up.
                // Scrolled up yourself (wheel, drag, scrollbar): it stays, and "New reply ↓" shows instead.
                property bool atEnd: true
                property bool unseen: false       // a reply came while scrolled up
                property bool pinning: false
                property real lastHeight: 0
                property int lastCount: 0
                function nearEnd() { return count === 0 || contentY + height >= originY + contentHeight + bottomMargin - 30; }
                function toEnd() {
                    pinning = true;
                    positionViewAtEnd();
                    pinning = false;
                    lastHeight = contentHeight;
                    lastCount = count;
                }
                function follow() { if (atEnd) { toEnd(); settle.restart(); } }
                // only the user moves the view when the content is the same size: a reset or growth is not a scroll
                onContentYChanged: if (!pinning && contentHeight === lastHeight && count === lastCount) {
                    atEnd = nearEnd();
                    if (atEnd) unseen = false;
                }
                onContentHeightChanged: { if (atEnd) Qt.callLater(follow); else lastHeight = contentHeight; }
                onHeightChanged: if (atEnd) Qt.callLater(follow)
                onCountChanged: {
                    if (atEnd || count <= 1) Qt.callLater(follow);
                    else { unseen = true; lastCount = count; }
                }
                onAtEndChanged: if (atEnd) unseen = false
                Timer { id: settle; interval: 120; onTriggered: list.follow() }   // the last late layout
                G.FastWheel { flick: list }
                delegate: ChatLine {
                    required property string d
                    readonly property var modelData: JSON.parse(d)
                    width: list.width - list.rightMargin
                    kind: modelData[0]
                    body: modelData[1]
                }
            }
            // "is working": its own place under the list. As the list's footer it was pushed out of view for one frame by every
            // new line, and came back when the list had scrolled: it blinked
            Item {
                id: workRow
                anchors { left: parent.left; right: parent.right; bottom: attachRow.top; leftMargin: 18 }
                height: page.running ? 34 : 0
                visible: page.running
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 7
                        height: 7
                        radius: 3.5
                        color: accent.color
                        SequentialAnimation on opacity {
                            running: page.running
                            loops: Animation.Infinite
                            NumberAnimation { to: 0.2; duration: 550 }
                            NumberAnimation { to: 1; duration: 550 }
                        }
                    }
                    Text {
                        text: qsTr("%1 is working …").arg(backend.aiName)
                        color: accent.text
                        font.family: "IBM Plex Sans"
                        font.pixelSize: G.Type.small
                    }
                }
            }
            Scroll { flick: list }
            // a reply came while scrolled up: back to the bottom
            Btn {
                visible: list.unseen && !list.atEnd
                primary: true
                anchors { horizontalCenter: list.horizontalCenter; bottom: list.bottom; bottomMargin: 10 }
                text: qsTr("New reply ↓")
                onClicked: { list.atEnd = true; list.unseen = false; list.follow(); }
            }

            // empty: one line about what the chat is
            Text {
                visible: page.chat.length === 0 && !page.running
                anchors.centerIn: list
                width: Math.min(list.width - 60, 480)
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: qsTr("%1 works in the %2 folder and follows the repo's rules (AGENTS.md / CLAUDE.md). Tagging and releasing is only done with Release.").arg(backend.aiName).arg(page.name)
                color: "#566173"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
                lineHeight: 1.2
            }

            // the pasted pictures, sent with the next message: a small preview, × takes one away
            Flow {
                id: attachRow
                anchors { left: parent.left; right: parent.right; bottom: inputRow.top; leftMargin: 14; rightMargin: 14; bottomMargin: page.attachments.length ? 8 : 0 }
                height: page.attachments.length ? implicitHeight : 0
                spacing: 8
                Repeater {
                    model: page.attachments
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: 76
                        height: 56
                        radius: 4
                        color: "#10151E"
                        border.width: 1
                        border.color: "#2A3445"
                        Image {
                            anchors { fill: parent; margins: 3 }
                            source: parent.modelData.url
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            sourceSize.width: 140
                        }
                        Rectangle {
                            anchors { top: parent.top; right: parent.right; margins: 2 }
                            width: 18
                            height: 18
                            radius: 9
                            color: xArea.containsMouse ? accent.color : "#0C1017"
                            Text { anchors.centerIn: parent; text: "×"; color: "#E6ECF5"; font.pixelSize: 13 }
                            MouseArea {
                                id: xArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: { const a = page.attachments.slice(); a.splice(index, 1); page.attachments = a; }
                            }
                        }
                    }
                }
            }

            Row {
                id: inputRow
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 }
                spacing: 8
                Rectangle { parent: inputRow.parent; anchors { left: parent.left; right: parent.right; bottom: inputRow.top } height: 1; color: "#1B2331" }
                G.FlatField {
                    id: field
                    v2: true
                    v2Color: "#10151E"
                    height: 50
                    width: parent.width - (meter.visible ? meter.width + parent.spacing : 0)
                           - (newChatBtn.visible ? newChatBtn.width + parent.spacing + 8 : 0) - (sendBtn.visible ? sendBtn.width + parent.spacing + 8 : 0)
                    fontSize: G.Type.small + 1
                    hint: page.running ? qsTr("%1 is working …").arg(backend.aiName) : qsTr("Write to %1 in %2 …  (Enter sends, Ctrl+V pastes a screenshot)").arg(backend.aiName).arg(page.name)
                    field.enabled: !page.running
                    onAccepted: page.send()
                    Component.onCompleted: field.objectName = "chatInput"   // Ctrl+V with a picture (gcpanel/paste.py)
                }
                // how full the chat's context is (tokens, quota on hover) – gcpanel/usage.py
                Item {
                    id: meter
                    property var u: ({ "chat": {}, "limits": [] })
                    function reload() { u = JSON.parse(backend.chatUsage(page.name)); }
                    Connections { target: backend; function onUsageChanged() { meter.reload(); } function onAiChanged() { meter.reload(); } }
                    Connections { target: page; function onNameChanged() { meter.reload(); } }
                    Component.onCompleted: reload()
                    readonly property var c: u.chat || {}
                    readonly property real fill: c.window ? Math.min(1, (c.context || 0) / c.window) : -1
                    readonly property int tokens: (c.input || 0) + (c.output || 0)
                    readonly property bool full: fill >= backend.newChatAt / 100
                    readonly property real quota: (u.limits || []).reduce((m, l) => Math.max(m, l.used || 0), 0)
                    function k(n) { return n >= 1e6 ? (n / 1e6).toFixed(1) + " M" : n >= 1000 ? Math.round(n / 1000) + " k" : String(n); }
                    function win(w) { return w === "five_hour" ? qsTr("5 hours") : w === "seven_day" ? qsTr("week") : w; }
                    visible: tokens > 0 || (c.context || 0) > 0 || quota > 0
                    width: visible ? meterRow.implicitWidth + 16 : 0
                    height: 28
                    anchors.verticalCenter: parent.verticalCenter
                    Row {
                        id: meterRow
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 6
                        Rectangle {   // the bar
                            visible: meter.fill >= 0
                            anchors.verticalCenter: parent.verticalCenter
                            width: 36
                            height: 4
                            radius: 2
                            color: "#1C2431"
                            Rectangle {
                                width: Math.max(2, parent.width * Math.max(0, meter.fill))
                                height: parent.height
                                radius: 2
                                color: meter.full ? accent.color : "#5C6880"
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: meter.fill >= 0 ? qsTr("context %1 %").arg(Math.round(meter.fill * 100))
                                                  : (meter.c.context || meter.tokens) > 0 ? qsTr("%1 tokens").arg(meter.k(meter.c.context || meter.tokens)) : ""
                            color: meter.full ? accent.text : meterArea.containsMouse ? "#C9D2DE" : "#7D899C"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.meta + 1
                        }
                        Text {   // the quota only when it is getting close
                            visible: meter.quota >= 0.8
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("quota %1 %").arg(Math.round(meter.quota * 100))
                            color: meter.quota >= 0.95 ? accent.errorBright : "#D9A54A"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.meta + 1
                        }
                    }
                    MouseArea { id: meterArea; anchors.fill: parent; hoverEnabled: true }
                    Rectangle {   // the details on hover
                        visible: meterArea.containsMouse
                        parent: page
                        z: 100
                        readonly property point at: meterArea.containsMouse ? meter.mapToItem(page, meter.width, 0) : Qt.point(0, 0)
                        x: Math.max(8, at.x - width)
                        y: at.y - height - 6   // above the input
                        width: 300
                        height: tipCol.implicitHeight + 20
                        radius: 8
                        color: "#0F141C"
                        border.color: "#222B3A"
                        Column {
                            id: tipCol
                            x: 12
                            y: 10
                            width: parent.width - 24
                            spacing: 4
                            Text {
                                width: parent.width
                                wrapMode: Text.Wrap
                                visible: meter.fill >= 0
                                text: qsTr("The context: %1 of %2 tokens. %3 resends all of it with every message.")
                                    .arg(meter.k(meter.c.context || 0)).arg(meter.k(meter.c.window || 0)).arg(backend.aiName)
                                      + (meter.c.setting ? " " + qsTr("%1 summarises the chat at %2 (your setting: %3).")
                                            .arg(backend.aiName).arg(meter.k(meter.c.window || 0)).arg(meter.c.setting) : "")
                                color: "#C9D2DE"
                                font.family: "IBM Plex Sans"
                                font.pixelSize: G.Type.meta + 1
                            }
                            Text {
                                width: parent.width
                                wrapMode: Text.Wrap
                                visible: meter.tokens > 0
                                text: qsTr("This chat so far: %1 tokens in, %2 out (most of what goes in is cached and cheaper).")
                                    .arg(meter.k(meter.c.input || 0)).arg(meter.k(meter.c.output || 0))
                                color: "#8B98AD"
                                font.family: "IBM Plex Sans"
                                font.pixelSize: G.Type.meta + 1
                            }
                            Repeater {
                                model: meter.u.limits || []
                                Text {
                                    required property var modelData
                                    width: parent.width
                                    text: qsTr("Quota, %1: %2 % used").arg(meter.win(modelData.window)).arg(Math.round((modelData.used || 0) * 100))
                                          + (modelData.resets ? "  ·  " + qsTr("resets %1").arg(new Date(modelData.resets * 1000).toLocaleString(Qt.locale(), "ddd HH:mm")) : "")
                                    color: (modelData.used || 0) >= 0.8 ? "#D9A54A" : "#8B98AD"
                                    font.family: "IBM Plex Sans"
                                    font.pixelSize: G.Type.meta + 1
                                }
                            }
                            Text {
                                width: parent.width
                                wrapMode: Text.Wrap
                                text: meter.full ? qsTr("Getting full: start a New chat for the next task – the old one stays under History.")
                                                 : qsTr("A New chat (or /clear) per task keeps it small.")
                                color: meter.full ? accent.text : "#5C6880"
                                font.family: "IBM Plex Sans"
                                font.pixelSize: G.Type.meta + 1
                            }
                        }
                    }
                }
                Btn {   // next to the meter: a new chat when this one is getting full (same as /clear, and to History)
                    id: newChatBtn
                    visible: !page.running && page.chat.length > 0
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("New chat")
                    selected: meter.full
                    onClicked: { backend.newChat(page.name); page.note(qsTr("New chat – the previous one is under History.")); }
                }
                Btn {
                    id: sendBtn
                    visible: page.running
                    anchors.verticalCenter: parent.verticalCenter
                    implicitWidth: 96
                    text: qsTr("Stop")
                    onClicked: backend.stop(page.name)
                }
            }
        }

        // ── Create with AI: the changes beside the chat ──
        ChangesPanel {
            id: changesPanel
            visible: page.changesOpen
            anchors { top: tabs.bottom; topMargin: 14; right: parent.right; bottom: parent.bottom }
            width: page.changesOnly ? parent.width : Math.round(parent.width * 0.45)
            name: page.name
            addon: page.addon
            running: page.running
            onLastChanged: changesCalm.restart()
            onOpenFile: (path) => page.openFile(path)
        }

        // ── Files (what the toc files load) and the read view for a file ──
        FileList {
            id: fileList
            visible: page.tab === "files" && (page.coding || !page.viewing)
            anchors { top: tabs.bottom; topMargin: 6; left: parent.left; bottom: parent.bottom }
            width: page.coding ? (page.sideChat ? Math.min(260, Math.max(200, parent.width * 0.2)) : Math.min(320, Math.max(240, parent.width * 0.26))) : parent.width
            compact: page.coding
            current: page.viewing && fileView.name === page.name ? fileView.path : ""
            name: page.name
            onOpenFile: (path) => page.openFile(path)
            onTocAction: (what) => page.action(what)
            onNote: (t) => page.note(t)
            onNewFile: (dir) => page.action("newfile:" + dir)
            onOpenAt: (path, line) => page.openFile(path, line)
            onReplaceAll: (params) => {
                if (fileView.dirtyIn(page.name).length)
                    page.note(qsTr("Save the file in the editor first – the replacement changes the files on disk."));
                else
                    page.action("replace:" + params);
            }
        }
        Rectangle {   // Code yourself: the divider between the file list and the editor
            visible: page.tab === "files" && page.coding
            anchors { top: tabs.bottom; left: fileList.right; leftMargin: 12; bottom: parent.bottom }
            width: 1
            color: "#161D29"
        }
        Text {   // Code yourself without an open file
            visible: page.tab === "files" && page.coding && !page.viewing
            anchors { top: tabs.bottom; topMargin: 24; left: fileList.right; leftMargin: 36; right: page.sideChat ? chatArea.left : parent.right; rightMargin: 16 }
            wrapMode: Text.WordWrap
            text: qsTr("Pick a file on the left (or Ctrl+P) – or create one with + New file.")
            color: "#566173"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
        FileView {
            id: fileView
            visible: page.tab === "files" && page.viewing
            showBack: !page.coding
            anchors { top: tabs.bottom; topMargin: 2; left: page.coding ? fileList.right : parent.left; leftMargin: page.coding ? 24 : 0
                      right: page.sideChat ? chatArea.left : parent.right; rightMargin: page.sideChat ? 16 : 0; bottom: parent.bottom }
            onBack: { page.viewing = false; fileList.forceActiveFocus(); }
            onNote: (t) => page.note(t)
            onCloseWindow: page.closeWindow()
            onEmptied: { page.viewing = false; fileList.forceActiveFocus(); }
            onShowUnsaved: (n, p) => page.showFile(n, p)
            onKeyPressed: (what) => page.quick(what)
            onUsesAsked: (word, text, line, col) => {
                if (!page.coding) page.viewing = false;   // Create with AI: the list instead of the editor
                fileList.showUses(word, fileView.path, text, line, col);
            }
            onRenameAsked: (params) => { fileList.closeUses(); page.action("rename:" + params); }
            onFindAll: (text) => page.searchAll(text)
            onAskedAi: { if (page.canSideChat) page.showSideChat(); else page.tab = "chat"; list.atEnd = true; }
        }

        // ── Commits ──
        ListView {
            id: commitList
            visible: page.tab === "commits"
            anchors { top: tabs.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: parent.bottom }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: ListModel { id: commitRows }
            G.FastWheel { flick: commitList }
            delegate: Item {
                id: cr
                required property string d
                readonly property var modelData: JSON.parse(d)
                required property int index
                readonly property string mark: page.unpushedSet.indexOf(modelData[0]) >= 0 ? "push"
                                              : page.addon && page.addon.release && page.sinceSet.indexOf(modelData[0]) >= 0 ? "release" : ""
                width: commitList.width - 12
                height: 40
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#141A24" }
                // right-click: Back to this version (not on the latest – it is already the one in effect)
                MouseArea {
                    id: crArea
                    anchors.fill: parent
                    acceptedButtons: Qt.RightButton
                    hoverEnabled: true
                    enabled: cr.index > 0
                    onClicked: (m) => commitMenu.popup(crArea, m.x, m.y,
                        [{ "id": "rollback:" + cr.modelData[0], "text": qsTr("Back to this version …") }])
                }
                Text {
                    id: hashText
                    anchors.verticalCenter: parent.verticalCenter
                    width: 70
                    text: cr.modelData[0]
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta + 1
                }
                Text {
                    anchors { left: hashText.right; right: statText.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight
                    text: cr.modelData[2]
                    color: "#D9E0EA"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Text {
                    id: statText
                    visible: !backLink.visible
                    anchors { right: dateText.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    text: cr.modelData[3] || ""
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
                Text {
                    id: dateText
                    visible: !backLink.visible
                    anchors { right: markText.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    text: S.shortDate(cr.modelData[1])
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
                Text {
                    id: markText
                    visible: !backLink.visible
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    width: 74
                    horizontalAlignment: Text.AlignRight
                    text: cr.mark === "push" ? qsTr("not pushed") : cr.mark === "release" ? qsTr("unreleased") : ""
                    color: cr.mark ? S.color(cr.mark, accent) : "#566173"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                }
                Text {
                    id: backLink
                    visible: cr.index > 0 && (crArea.containsMouse || linkArea.containsMouse)
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    text: qsTr("Back to this version …")
                    color: linkArea.containsMouse ? accent.color : "#8B98AD"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.meta + 1
                    MouseArea {
                        id: linkArea
                        anchors { fill: parent; margins: -6 }
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: page.action("rollback:" + cr.modelData[0])
                    }
                }
            }
            footer: Text {
                visible: commitList.count === 0
                topPadding: 16
                text: page.addon && page.addon.loaded ? qsTr("No commits yet.") : qsTr("Reading …")
                color: "#566173"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
        }
        Scroll { flick: commitList }
        ContextMenu {
            id: commitMenu
            overlay: page
            onPicked: (id) => page.action(id)
        }

        // ── Changes (git log -p, the three latest) ──
        RichView {
            id: diffView
            visible: page.tab === "diff"
            anchors { top: tabs.bottom; topMargin: 12; left: parent.left; right: parent.right; bottom: parent.bottom }
            color: "transparent"
            border.width: 0
            html: ""
            property string loadedFor: ""
        }
    }

    // a file from the list (or "file:" from Main): a tab of its own in the editor
    // line = to that line (search hit), 0 = where you were
    function openFile(path, line) {
        if (fileView.name === page.name && fileView.path === path && fileView.info) {
            page.showFile(page.name, path);
            if (line)
                fileView.goTo(path, line);
            return;
        }
        fileView.nextLine = line || 0;
        fileView.wantFocus = !!line;
        page.showFile(page.name, path);
    }
    Shortcut {   // outside the editor (in the editor Monaco sends the selection along, GA:findall)
        sequence: "Ctrl+Shift+F"
        enabled: page.visible && !fileView.editorFocus
        onActivated: page.searchAll("")
    }
    // the editor's keys when the cursor is not in the code (there the page sends them: "GA:key:…")
    Shortcut { sequence: "Ctrl+P"; enabled: page.visible && !fileView.editorFocus && page.name; onActivated: page.quick("quick") }
    Shortcut { sequence: "Ctrl+T"; enabled: page.visible && !fileView.editorFocus && page.name; onActivated: page.quick("all") }
    Shortcut { sequence: "Ctrl+Shift+O"; enabled: fileView.visible && !fileView.editorFocus; onActivated: page.quick("symbols") }
    Shortcut { sequence: "Ctrl+W"; enabled: fileView.visible && !fileView.editorFocus; onActivated: fileView.act("close") }
    Shortcut { sequences: ["Ctrl+Tab", "Ctrl+PgDown"]; enabled: fileView.visible && !fileView.editorFocus; onActivated: fileView.act("next") }
    Shortcut { sequences: ["Ctrl+Shift+Tab", "Ctrl+PgUp"]; enabled: fileView.visible && !fileView.editorFocus; onActivated: fileView.act("prev") }
    QuickOpen {
        id: quickOpen
        recent: fileView.here.slice().sort((a, b) => b.used - a.used).map(t => t.path)
        onOpenAt: (path, line) => { page.openFile(path, line); if (!line) fileView.focusCode(); }
        onClosed: if (fileView.visible) fileView.focusCode()
    }
    function quick(what) {
        const mine = fileView.visible && fileView.name === page.name;
        if (mine) fileView.getText(text => quickOpen.show(what, page.name, fileView.path, text || ""));
        else quickOpen.show(what, page.name, "", "");
    }
    // Ctrl+Shift+F: search all files (the file list shows: in Create with AI the editor is swapped for the list)
    function searchAll(text) {
        page.tab = "files";
        if (!page.coding)
            page.viewing = false;
        fileList.search(text || "");
    }
    function showFile(n, path) {
        if (n !== page.name)
            page.action("goto:" + n);
        page.tab = "files";
        page.viewing = true;
        if (!(fileView.name === n && fileView.path === path && fileView.info))
            fileView.open(n, path);
    }
    // to the file in the editor (another addon if it belongs there)
    function goToEditor() {
        if (fileView.name !== page.name)
            page.action("goto:" + fileView.name);
        page.tab = "files";
        page.viewing = true;
    }
    function forget(names) { fileView.forget(names); }
    function askClose() {
        if (fileView.dirty) page.goToEditor();
        fileView.askClose();
    }
    function send() {
        if (page.running || (field.text.trim() === "" && !page.attachments.length))
            return;
        if (page.attachments.length)
            backend.sendWithImages(page.name, field.text, JSON.stringify(page.attachments.map(a => a.path)));
        else
            backend.send(page.name, field.text);
        field.text = "";
        page.attachments = [];
        list.atEnd = true;
    }
    function loadDiff() {
        if (page.tab !== "diff" || !page.name || diffView.loadedFor === page.name + "|" + (page.addon.recent && page.addon.recent.length ? page.addon.recent[0][0] : ""))
            return;
        diffView.loadedFor = page.name + "|" + (page.addon.recent && page.addon.recent.length ? page.addon.recent[0][0] : "");
        diffView.html = "<span style='color:#7D899C'>" + qsTr("Reading …") + "</span>";
        backend.recentDiff(page.name);
    }
    Connections {
        target: backend
        function onImagesPasted(data) { page.attachments = page.attachments.concat(JSON.parse(data)); }
    }
    Connections {
        target: backend
        function onRecentReady(n, h) { if (n === page.name) { diffView.html = h; diffView.toTop(); } }
    }
    onChatChanged: {
        const stay = list.atEnd;
        Rows.grow(chatRows, chat);
        if (stay && chatArea.visible && list.count) {   // down in the same frame as the new line (follow() is one frame late: a jump)
            list.forceLayout();
            list.toEnd();
        }
    }
    onTabChanged: {
        if (coding && tab === "chat") {   // Code yourself has no chat tab of its own (with AI the chat is beside the editor)
            tab = "files";
            return;
        }
        loadDiff();
        if (tab === "chat") field.field.forceActiveFocus();
    }
    onAddonChanged: {   // the state was reread: the files may have changed
        Rows.sync(commitRows, addon && addon.recent ? addon.recent : [], c => c[0]);
        loadDiff();
        if (tab === "files") { fileList.load(true); if (viewing) fileView.reload(); }
    }
    // mode switched: the main view (Chat ↔ Editor) first
    onCodingChanged: if (tab === "chat" || tab === "files") tab = coding ? "files" : "chat"
    onNameChanged: {
        logAll = false;
        attachments = [];
        quickOpen.visible = false;
        const last = fileView.latest(name);   // the files stay open until you come back
        if (last) fileView.open(name, last.path, true);
        viewing = !!last && (coding || fileView.dirty);
        list.atEnd = true;
        Qt.callLater(list.positionViewAtEnd);
        commitList.positionViewAtBeginning();
        if (visible && tab === "chat") field.field.forceActiveFocus();
    }
}
