// Monaco (editor/index.html) in a WebEngineView. show(d) with d = editor.read ({path, text, lang, original});
// original ≠ null → diff view inside the file (the new side can be edited). The page loads once and is reused.
// Every open file is a tab in the page (d.key; FileView has the list): closeTab(key) drops it.
// Back from the page via the console: "GA:save" (Ctrl+S) → saveRequested, "GA:dirty:1|0:<key>" → dirtySet(key, unsaved),
// "GA:key:<what>" → keyPressed, "GA:uses:{…}"/"GA:rename:{…}" → usesRequested/renameRequested.
// getText(cb) fetches the text, getSaveText(key, cb) the text to save, markSaved(key) = that text is saved.
// The errors on the lines: "GA:lint" → lintRequested(text, version) → FileView asks backend.lintFile → marks(json, version);
// "GA:marks:<errors>:<warnings>" → errors/warnings. nextProblem() = to the next error. lintAgain() = check again.
// WoW's API: once the page has loaded it asks for backend.editorApi() → apiData → gaApi(data, the texts below) – suggestions,
// hover and parameter help in Lua (a new index after a fetch is sent again).
// AI: right-click in the code → "GA:ai:{kind, from, to, code, problems}" → aiRequested (FileView sends it to the chat).
// No network and no other pages: everything except editor/index.html is blocked.
import QtQuick
import QtWebEngine

WebEngineView {
    id: web
    property var pending: null
    property bool ready: false
    property int errors: 0
    property int warnings: 0
    signal saveRequested()
    signal dirtySet(string key, bool unsaved)
    signal keyPressed(string what)
    signal usesRequested(var d)
    signal renameRequested(var d)
    signal lintRequested(string key, string text, int version)
    signal aiRequested(var d)
    signal gotoRequested(string path, int line)
    signal findAllRequested(string text)          // Ctrl+Shift+F: search all files   // Ctrl+click on something defined in another file in the addon
    // the right-click menu's AI options (the AI's name from backend.aiName – no name hard-coded); null = no AI connected
    readonly property var aiLabels: !backend.aiConnected ? null : ({
        "explain": qsTr("Explain this"),
        "fix": qsTr("Let %1 fix the problem on the line").arg(backend.aiName),
        "ask": qsTr("Ask %1 about this …").arg(backend.aiName)
    })
    onAiLabelsChanged: if (ready) runJavaScript("gaAiLabels(" + JSON.stringify(aiLabels) + ")")
    readonly property var nameLabels: ({ "uses": qsTr("Where is it used?"), "rename": qsTr("Rename …") })
    onNameLabelsChanged: if (ready) runJavaScript("gaLabels(" + JSON.stringify(nameLabels) + ")")
    // the texts in the hover and the suggestions (the page has no translation of its own)
    readonly property var apiLabels: ({
        "functions": qsTr("%1 functions"),
        "methodOn": qsTr("Method on: %1"),
        "event": qsTr("Event. The handler gets: %1"),
        "eventPlain": qsTr("Event in the game."),
        "deprecated": qsTr("Old name, only works with loadDeprecationFallbacks – use %1."),
        "deprecatedGone": qsTr("Old name, on its way out of the game."),
        "example": qsTr("Not documented. Example from Blizzard's code:"),
        "definedAt": qsTr("%1, line %2")
    })

    Connections {
        target: backend
        function onApiData(json) {
            if (web.ready)
                web.runJavaScript("gaApi(" + (json || "null") + "," + JSON.stringify(web.apiLabels) + ")");
        }
    }
    url: editorUrl
    backgroundColor: "#0A0D13"
    settings.javascriptCanOpenWindows: false
    settings.localContentCanAccessRemoteUrls: false
    settings.showScrollBars: false
    settings.javascriptCanAccessClipboard: true
    settings.javascriptCanPaste: true

    function show(d) {
        pending = d;
        if (ready)
            push();
    }
    function push() {
        if (!pending)
            return;
        runJavaScript("gaShow(" + JSON.stringify({ key: pending.key || "", path: pending.path || "", text: pending.text || "",
                                                   lang: pending.lang || "plaintext",
                                                   original: pending.original === undefined ? null : pending.original,
                                                   line: pending.line || 0, readOnly: !!pending.readOnly,
                                                   keep: !!pending.keep, force: !!pending.force, focus: !!pending.focus }) + ")");
        pending = null;
    }
    function getText(cb) { runJavaScript("gaValue()", cb); }
    function getSaveText(key, cb) { runJavaScript("gaSaveText(" + JSON.stringify(key) + ")", cb); }   // trailing spaces removed on changed lines
    function markSaved(key) { runJavaScript("gaSaved(" + JSON.stringify(key) + ")"); }
    function closeTab(key) { if (ready) runJavaScript("gaClose(" + JSON.stringify(key) + ")"); }
    function marks(json, version) { runJavaScript("gaMarks(" + json + "," + version + ")"); }
    function nextProblem() { forceActiveFocus(); runJavaScript("gaNextProblem()"); }
    function lintAgain() { if (ready) runJavaScript("gaLintSoon(0)"); }
    function symbols(json) { if (ready) runJavaScript("gaSymbols(" + json + ")"); }   // the addon's own functions
    function find() { forceActiveFocus(); runJavaScript("gaFind()"); }
    function reveal(line) { forceActiveFocus(); runJavaScript("gaReveal(" + (line | 0) + ")"); }
    function focusEditor() { forceActiveFocus(); runJavaScript("gaFocus()"); }

    onLoadingChanged: (info) => {
        if (info.status === WebEngineLoadingInfo.LoadSucceededStatus) {
            ready = true;
            runJavaScript("gaAiLabels(" + JSON.stringify(aiLabels) + ");gaLabels(" + JSON.stringify(nameLabels) + ")");
            push();
            backend.editorApi();
        }
    }
    onJavaScriptConsoleMessage: (level, message, line, source) => {
        if (message === "GA:save")
            web.saveRequested();
        else if (message.indexOf("GA:dirty:") === 0)
            web.dirtySet(message.slice(11), message[9] === "1");
        else if (message.indexOf("GA:key:") === 0)
            web.keyPressed(message.slice(7));
        else if (message.indexOf("GA:uses:") === 0)
            web.usesRequested(JSON.parse(message.slice(8)));
        else if (message.indexOf("GA:rename:") === 0)
            web.renameRequested(JSON.parse(message.slice(10)));
        else if (message.indexOf("GA:ai:") === 0) {
            try { web.aiRequested(JSON.parse(message.slice(6))); } catch (e) {}
        }
        else if (message.indexOf("GA:findall:") === 0)
            web.findAllRequested(message.slice(11));
        else if (message.indexOf("GA:goto:") === 0) {
            try { const g = JSON.parse(message.slice(8)); web.gotoRequested(g.path, g.line || 1); } catch (e) {}
        }
        else if (message === "GA:lint")
            runJavaScript("gaLintData()", d => { if (d) web.lintRequested(d.key, d.text, d.v); });
        else if (message.indexOf("GA:marks:") === 0) {
            const n = message.slice(9).split(":");
            web.errors = parseInt(n[0]) || 0;
            web.warnings = parseInt(n[1]) || 0;
        }
    }
    onNavigationRequested: (req) => {
        if (req.url.toString() !== editorUrl.toString())
            req.action = WebEngineNavigationRequest.IgnoreRequest;
    }
    onContextMenuRequested: (req) => req.accepted = true   // Monaco's own menu is used
    onNewWindowRequested: (req) => {}
}
