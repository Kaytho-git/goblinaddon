// Monaco (editor/index.html) i en WebEngineView. show(d) med d = editor.read ({path, text, lang, original});
// original ≠ null → diffvy inuti filen (den nya sidan går att redigera). Sidan laddas en gång och återanvänds.
// Tillbaka från sidan via konsolen: "GA:save" (Ctrl+S) → saveRequested, "GA:dirty:1|0" → dirty.
// getText(cb) hämtar texten, markSaved() = det som står nu är sparat.
// Felen på raderna: "GA:lint" → lintRequested(text, version) → FileView frågar backend.lintFile → marks(json, version);
// "GA:marks:<fel>:<varningar>" → errors/warnings. nextProblem() = till nästa fel. lintAgain() = kontrollera igen.
// WoW:s API: när sidan laddats ber den om backend.editorApi() → apiData → gaApi(data, texterna nedan) – förslag,
// hovring och parameterhjälp i Lua (nytt index efter en hämtning skickas igen).
// AI: högerklick i koden → "GA:ai:{kind, from, to, code, problems}" → aiRequested (FileView skickar till chatten).
// Inget nät och inga andra sidor: allt utom editor/index.html stoppas.
import QtQuick
import QtWebEngine

WebEngineView {
    id: web
    property var pending: null
    property bool ready: false
    property bool dirty: false
    property int errors: 0
    property int warnings: 0
    signal saveRequested()
    signal lintRequested(string text, int version)
    signal aiRequested(var d)
    signal gotoRequested(string path, int line)
    signal findAllRequested(string text)          // Ctrl+Shift+F: sök i alla filer   // Ctrl+klick på något som står i en annan fil i addonen
    // högerklicksmenyns AI-val (AI:ns namn ur backend.aiName – inget namn hårdkodat); null = ingen AI inkopplad
    readonly property var aiLabels: !backend.aiConnected ? null : ({
        "explain": qsTr("Explain this"),
        "fix": qsTr("Let %1 fix the problem on the line").arg(backend.aiName),
        "ask": qsTr("Ask %1 about this …").arg(backend.aiName)
    })
    onAiLabelsChanged: if (ready) runJavaScript("gaAiLabels(" + JSON.stringify(aiLabels) + ")")
    // texterna i hovringen och förslagen (sidan har ingen egen översättning)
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
        runJavaScript("gaShow(" + JSON.stringify({ path: pending.path || "", text: pending.text || "",
                                                   lang: pending.lang || "plaintext",
                                                   original: pending.original === undefined ? null : pending.original,
                                                   line: pending.line || 0, readOnly: !!pending.readOnly }) + ")");
        pending = null;
    }
    function getText(cb) { runJavaScript("gaValue()", cb); }
    function getSaveText(cb) { runJavaScript("gaSaveText()", cb); }   // mellanslag sist bort på ändrade rader
    function markSaved() { dirty = false; runJavaScript("gaSaved()"); }
    function marks(json, version) { runJavaScript("gaMarks(" + json + "," + version + ")"); }
    function nextProblem() { forceActiveFocus(); runJavaScript("gaNextProblem()"); }
    function lintAgain() { if (ready) runJavaScript("gaLintSoon(0)"); }
    function symbols(json) { if (ready) runJavaScript("gaSymbols(" + json + ")"); }   // addonens egna funktioner
    function find() { forceActiveFocus(); runJavaScript("gaFind()"); }
    function reveal(line) { forceActiveFocus(); runJavaScript("gaReveal(" + (line | 0) + ")"); }
    function focusEditor() { forceActiveFocus(); runJavaScript("gaFocus()"); }

    onLoadingChanged: (info) => {
        if (info.status === WebEngineLoadingInfo.LoadSucceededStatus) {
            ready = true;
            runJavaScript("gaAiLabels(" + JSON.stringify(aiLabels) + ")");
            push();
            backend.editorApi();
        }
    }
    onJavaScriptConsoleMessage: (level, message, line, source) => {
        if (message === "GA:save")
            web.saveRequested();
        else if (message.indexOf("GA:dirty:") === 0)
            web.dirty = message.slice(9) === "1";
        else if (message.indexOf("GA:ai:") === 0) {
            try { web.aiRequested(JSON.parse(message.slice(6))); } catch (e) {}
        }
        else if (message.indexOf("GA:findall:") === 0)
            web.findAllRequested(message.slice(11));
        else if (message.indexOf("GA:goto:") === 0) {
            try { const g = JSON.parse(message.slice(8)); web.gotoRequested(g.path, g.line || 1); } catch (e) {}
        }
        else if (message === "GA:lint")
            runJavaScript("gaLintData()", d => { if (d) web.lintRequested(d.text, d.v); });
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
    onContextMenuRequested: (req) => req.accepted = true   // Monacos egen meny används
    onNewWindowRequested: (req) => {}
}
