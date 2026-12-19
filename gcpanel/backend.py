"""Backend för Qt/QML-fönstret: registret, status per addon och glaset. Logiken ligger i de andra
modulerna (gitinfo, release, newaddon, claude_run …) – här bara det QML behöver."""
import json
import os
import re
import sys
import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import adopt, ai, basedon, apicalls, apicheck, bugs, build, changelog, chatlog, claude_run, curseforge, dropunreleased, editor, gitinfo, i18n, icons, importer, look, newaddon, patchreport, popdata, proc, registry, release, package, removeaddon, rollback, search, setup, symbols, toc, tocedit, tocfiles, update, wowapi, wowcheck


def dot(st):
    """ok / warn / bad för menyns prick."""
    if st.error or st.behind or st.toc_missing or (st.luacheck and st.luacheck[0] != 0):
        return "bad"
    if st.since_tag or st.unpushed or st.tracked:
        return "warn"
    return "ok"


def status_dict(addon, st):
    return {
        "name": addon.name, "repo": addon.repo, "workdir": addon.workdir, "release": addon.release,
        "tagged": addon.tagged, "branch": addon.branch, "seasonal": addon.seasonal,
        "loaded": True, "error": st.error, "version": st.version, "tag": st.tag,
        "sinceTag": [list(c) for c in st.since_tag], "sameAsTag": st.same_as_tag, "unpushed": [list(c) for c in st.unpushed],
        "behind": st.behind, "tracked": st.tracked, "untracked": len(st.untracked),
        "tocMissing": st.toc_missing,
        "luacheck": None if st.luacheck is None else st.luacheck[0],
        "luacheckText": None if st.luacheck is None else st.luacheck[1][:6000],
        "recent": [list(c) for c in st.recent], "dot": dot(st),
    }


class Backend(QObject):
    statusChanged = Signal()
    busyChanged = Signal()
    _statusDone = Signal(str, str)   # från arbetstråden: namn, json (körs i GUI-tråden)
    chatChanged = Signal()
    runningChanged = Signal()
    _chatAdd = Signal(str, str, str)           # från Claude-tråden: addon, sort, text
    _runDone = Signal(str, object, object, str)
    planReady = Signal(int, str)     # token, json {ok, html, text}
    planDone = Signal(int, str)      # token, json {ok, html}
    suggestDone = Signal(str, str, str)   # addon, utkast, fel
    recentReady = Signal(str, str)   # addon, html
    filesReady = Signal(str, str)    # addon, json (tocfiles.files)
    fileReady = Signal(str, str, str)   # addon, fil, json (editor.read)
    editorChanged = Signal()
    workModeChanged = Signal()           # också "AI inkopplad" (aiConnected)           # läget: "ai" (Skapa med AI – chatten först) | "code" (Koda själv – editorn först)
    fileShown = Signal(str, str)      # addon, fel ("" = ok) från showInFolder
    fileSaved = Signal(str, str, str)  # addon, fil, json (editor.save)
    problemsReady = Signal(str, str, int, str)  # addon, fil, textens version i editorn, json (editor.lint + bug_marks)
    searchReady = Signal(str, int, str)   # addon, sökningens nummer, json (search.find)
    symbolsReady = Signal(str, str, str)  # addon, fil, json (symbols.table: addonens egna funktioner för editorn)
    patchLineChanged = Signal()
    addonAdded = Signal(str)
    iconsChanged = Signal()
    activityChanged = Signal()
    fetchedChanged = Signal()
    aiChanged = Signal()
    _modelsDone = Signal(bool)           # från tråden: modellistorna (ai.refresh_models) lästa (True = någon ändrades)
    lookChanged = Signal()
    _iconsDone = Signal(str)
    setupChanged = Signal()
    languageChanged = Signal()
    bugsChanged = Signal()
    _bugsDone = Signal(str, object)   # från tråden: json {addon: [fel]}, filernas stämpel
    _buildDone = Signal(str, int, int)   # från tråden: version, interface, antal addons som saknar det
    newBuild = Signal(str)               # ny patch medan fönstret är öppet: kort text till win.say
    apiCheckChanged = Signal()           # API-kollen/AI-rapporten (patchrutan)
    _apiDone = Signal(object, bool)      # från tråden: resultatet, notis efteråt
    _reportDone = Signal(object, str)    # från AI-tråden: result-händelsen, fel
    _reportStep = Signal(str)
    _notifyOpen = Signal(str)            # från notisens tråd: aktiveringstoken
    openPatch = Signal()                 # klick på notisen → fönstret fram + patchrutan
    wowapiChanged = Signal()             # indexet (wowapi.py) är nytt eller hämtas/hämtat
    apiData = Signal(str)                # utdraget till editorn (wowapi.editor_json), "" = inget index
    _wowapiDone = Signal(str)
    setupScanned = Signal(str)   # json {wow: [...], tools: {...}}
    loginChecked = Signal(str, str)   # program, json setup.login_status
    importScanned = Signal(str)  # json importer.scan() eller {error}
    adoptScanned = Signal(str)   # json [adopt.candidates()] eller {error}
    baseScanned = Signal(str)    # json [{folder, title}] – Ny addon → Bygger på …
    _baseReady = Signal(str, str)    # från tråden: addon, frågan till AI:n
    _baseSeenDone = Signal(str)
    _ciDone = Signal(str, object)   # från tråden: addon, package.build_status (uppladdningen på GitHub)
    updateChanged = Signal()     # uppdateringen av GoblinAddon själv (update.py): kollad / kollas
    updateFound = Signal(str)    # något nytt hittades nu (kort text till win.say)
    updateApplied = Signal(str)  # json {ok, log, pip}
    _updateDone = Signal(object)

    def __init__(self):
        super().__init__()
        self._load_registry()
        self._busy = set()
        self._builds = {}       # addon → package.build_status (senaste uppladdningen på GitHub)
        self._ciDone.connect(self._on_ci)
        self._baseReady.connect(self._on_base_ready)
        self._baseSeenDone.connect(self.refresh_one)
        self._statusDone.connect(self._on_status)
        # chatten: pågående session per addon (fönstret), allt annat är Historik i state/chats/
        self._open = set()      # addons vars pågående session har fått sin rubrik i filen
        self._started = set()   # addons som fått en ny Claude-session den här programstarten
        self._runs = {}
        self._finished = {}
        self._chatAdd.connect(self.chatAdd)
        self._runDone.connect(self._on_run_done)
        self._icons = {}
        self._iconsDone.connect(self._on_icons)
        self._activity = {}      # addon → {"since": ms, "last": text} medan Claude arbetar
        self._fetching = False
        self._fetched = 0        # ms, senaste lyckade hämtning från GitHub (0 = inte den här starten)
        self._patch_total = 0
        self._plan = None        # (token, plan, addon) – den senast visade planen, den enda som kan köras
        self._token = 0
        self._queue = []         # patchkollen: addons kvar
        self._patch_line = ""
        self.win = None
        self.engine = None
        # Lua-felen från spelet (BugSack): filen bevakas, läses i en tråd när den ändrats
        self._bugs = {}
        self._bugs_stamp = None
        self._bugsDone.connect(self._on_bugs)
        self._bugs_timer = QTimer(self)
        self._bugs_timer.setInterval(3000)
        self._bugs_timer.timeout.connect(self._check_bugs)
        # spelets build (.build.info): samma timer, notis vid ny patch (build.py)
        self._build_stamp = None
        self._buildDone.connect(self._on_build)
        self._lacking = 0
        self._api_running = False
        self._report_run = None
        self._report_step = ""
        self._apiDone.connect(self._on_api_done)
        self._reportDone.connect(self._on_report_done)
        self._reportStep.connect(self._on_report_step)
        self._notifyOpen.connect(self._on_notify_open)
        self._modelsDone.connect(self._on_models)
        QTimer.singleShot(0, self._refresh_models)
        self._bugs_timer.timeout.connect(self._check_build)
        self._bugs_timer.start()
        QTimer.singleShot(0, self._check_bugs)
        QTimer.singleShot(0, self._check_build)
        self.look_check = None   # look.install(engine): läser om accent/look direkt efter ett val
        # WoW:s API för editorn (wowapi.py): hämtas/kopieras i en tråd vid start, var 6:e timme och efter patchen
        self._wowapi_running = False
        self._wowapi_error = ""
        self._api_json = None
        self._search_seq = 0
        self._last_syms = {}     # (addon, fil) → senaste symbols.table som skickats till editorn
        self._wowapiDone.connect(self._on_wowapi)
        self._wowapi_timer = QTimer(self)
        self._wowapi_timer.setInterval(6 * 3600 * 1000)
        self._wowapi_timer.timeout.connect(self._start_wowapi)
        self._wowapi_timer.start()
        QTimer.singleShot(4000, self._start_wowapi)
        self._update = {}            # update.check()
        self._update_checking = False
        self._update_seen = set()    # det som redan sagts till om (en gång per nytt)
        self._updateDone.connect(self._on_update)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(3 * 3600 * 1000)   # var tredje timme, och vid start (start_update_checks)
        self._update_timer.timeout.connect(self.checkUpdate)

    def _load_registry(self):
        self.reg = registry.load()
        self.version, self.interface_ = (toc.read_build(self.reg.wow_root, self.reg.product)
                                         if self.reg.wow_root else (None, None))
        self._status = {a.name: {"name": a.name, "loaded": False, "dot": "", "release": a.release,
                                 "workdir": a.workdir, "repo": a.repo} for a in self.reg.addons}
        self._chats = {a.name: [] for a in self.reg.addons}

    # ── språket (i18n.py): byts direkt, QML:s qsTr räknas om ──
    @Property(str, notify=languageChanged)
    def languages(self):
        return json.dumps({"current": i18n.language(), "list": i18n.LANGUAGES}, ensure_ascii=False)

    @Slot(str)
    def setLanguage(self, lang):
        i18n.set_language(lang)
        if self.engine:
            self.engine.retranslate()
        self.languageChanged.emit()
        self.setupChanged.emit()   # wowLine m.m. kommer från Python
        self.aiChanged.emit()

    # ── inställningarna och guiden vid första starten (setup.py) ──
    @Property(bool, notify=setupChanged)
    def setupNeeded(self):
        return not registry.REGISTRY

    @Property(bool, notify=setupChanged)
    def useGithub(self):
        return setup.use_github()

    @Property(str, notify=setupChanged)
    def setupState(self):
        s = setup.load() or {}
        return json.dumps({"workspace": s.get("workspace") or "", "github": s.get("github") or "",
                           "githubUser": s.get("github_user") or "", "wowRoot": self.reg.wow_root,
                           "defaultWorkspace": setup.default_workspace(), "registry": registry.REGISTRY or "",
                           "test": setup.TEST_DIR or "", "ai": ai.load()["provider"] if ai.connected() or not ai.chosen()
                           else "none", "aiChosen": ai.chosen()},
                          ensure_ascii=False)

    @Slot()
    def setupScan(self):
        """Letar efter WoW och kollar git/claude/gh i en tråd → setupScanned."""
        def work():
            try:
                cur = self.reg.wow_root
                same = lambda p: cur and os.path.realpath(p) == os.path.realpath(cur)  # noqa: E731
                out = {"wow": [cur if same(p) else p for p in setup.find_wow()], "tools": setup.tools()}
            except Exception as e:  # noqa: BLE001
                out = {"wow": [], "tools": {}, "error": str(e)[:200]}
            self.setupScanned.emit(json.dumps(out, ensure_ascii=False))
        self._thread(work)

    @Slot(str, result=str)
    def checkWow(self, path):
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        path = path.rstrip("/\\")
        if os.path.basename(path).startswith("_") and setup.is_wow(os.path.dirname(path)):
            path = os.path.dirname(path)   # valde _retail_ i stället för WoW-mappen
        return json.dumps({"path": path, "ok": setup.is_wow(path),
                           "addons": os.path.isdir(setup.addons_dir(path))}, ensure_ascii=False)

    @Slot(str, result=str)
    def localPath(self, url):
        return QUrl(url).toLocalFile() if url.startswith("file:") else url

    @Slot(str, str, bool, str, result=str)
    def setupFinish(self, wow_root, workspace, github, provider):
        """Guiden klar: sparar, skapar arbetsmapp/register, AI-valet ("none" = utan AI), läser om allt."""
        try:
            done = setup.finish(wow_root, workspace, github)
        except Exception as e:  # noqa: BLE001
            return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
        if provider == "none":
            ai.set_connected(False)
        elif provider in ai.PROVIDERS:
            if ai.load()["provider"] != provider:
                ai.save("provider", provider)
            ai.set_connected(True)
        self.aiChanged.emit()
        self.workModeChanged.emit()
        self._reload()
        return json.dumps({"ok": True, "done": done}, ensure_ascii=False)

    @Slot(str, result=str)
    def setWow(self, wow_root):
        """Inställningar: byt WoW-mapp i registret."""
        try:
            if not setup.is_wow(wow_root):
                raise ValueError(i18n.t("Not a WoW folder (no .build.info)."))
            setup.set_wow(wow_root)
        except Exception as e:  # noqa: BLE001
            return str(e)
        self._reload()
        return ""

    @Slot(bool)
    def setGithub(self, on):
        """Inställningar: GitHub för nya addons (befintliga behåller sitt)."""
        user = setup.github_login_now() if on else None
        setup.save(github="gh" if on else "local", **({"github_user": user} if user else {}))
        self.setupChanged.emit()

    @Slot(str)
    def openLogin(self, tool):
        """Öppnar en terminal med inloggningen (gh auth login, claude auth login, codex login …)."""
        cmd = setup.login_command(tool)
        if cmd:
            setup.open_terminal(cmd)

    # ── Hämta mina addons från GitHub (importer.py): läs → välj → planen ──
    @Slot()
    def importScan(self):
        def work():
            try:
                self._import_scan = importer.scan(self.reg)
                out = self._import_scan
            except Exception as e:  # noqa: BLE001
                out = {"error": str(e)[:300]}
            self.importScanned.emit(json.dumps(out, ensure_ascii=False))
        self._thread(work)

    @Slot()
    def adoptScan(self):
        """Lägg till befintlig addon: mapparna i AddOns som inte är med (läser bara, i en tråd)."""
        def work():
            try:
                out = {"folders": adopt.candidates(self.reg)}
            except Exception as e:  # noqa: BLE001
                out = {"error": str(e)[:300]}
            self.adoptScanned.emit(json.dumps(out, ensure_ascii=False))
        self._thread(work)

    @Slot(str)
    def checkLogin(self, tool):
        """Guiden efter "Logga in": kollar bara det programmet, i en tråd → loginChecked."""
        def work():
            try:
                out = setup.login_status(tool)
            except Exception as e:  # noqa: BLE001
                out = {"error": str(e)[:200]}
            self.loginChecked.emit(tool, json.dumps(out, ensure_ascii=False))
        self._thread(work)

    def _reload(self):
        registry.configure()
        self._load_registry()
        self._check_bugs(force=True)
        self.setupChanged.emit()
        self.statusChanged.emit()
        self.chatChanged.emit()
        self.load_icons()
        self.refresh(False)
        self._start_wowapi()

    # ── WoW:s API för editorn (wowapi.py) ──
    def _start_wowapi(self, force=False):
        if self._wowapi_running or (self._api_running and not force):   # API-kollen hämtar: vänta på den
            return
        self._wowapi_running = True
        self.wowapiChanged.emit()
        iface, net = self.interface_ or 0, not os.environ.get("GOBLINADDON_SHOT")

        def work():
            try:
                r = wowapi.ensure(iface, net=net, force=force)
            except Exception as e:  # noqa: BLE001
                r = str(e)[:200]
            self._wowapiDone.emit(r)
        self._thread(work)

    def _on_wowapi(self, result):
        self._wowapi_running = False
        self._wowapi_error = "" if result in ("", "fetched") else result
        if result == "fetched":
            self._api_json = None
            self.editorApi()   # öppna editorer får det nya
        self.wowapiChanged.emit()

    @Property(str, notify=wowapiChanged)
    def wowapiState(self):
        """{running, fetched (s, 0 = inget), error} för Inställningar."""
        i = wowapi.info() or {}
        return json.dumps({"running": self._wowapi_running, "fetched": i.get("fetched", 0),
                           "error": self._wowapi_error}, ensure_ascii=False)

    @Slot()
    def wowapiRefresh(self):
        self._start_wowapi(force=True)

    # ── uppdatering av GoblinAddon själv (update.py) ──
    def start_update_checks(self):
        """Från goblinaddon.py (inte i en provbild): kolla strax efter start och sedan var tredje timme."""
        QTimer.singleShot(8000, self.checkUpdate)
        self._update_timer.start()

    @Slot(str)
    def reportProblem(self, current):
        """Rapportera ett problem: mallen på GitHub i webbläsaren, med version och system ifyllda."""
        QDesktopServices.openUrl(QUrl(update.report_url(current)))

    @Property(str, notify=updateChanged)
    def updateInfo(self):
        """JSON: update.check() + checking + version (inställningarna, rutan Uppdatering)."""
        d = dict(self._update)
        d["checking"] = self._update_checking
        d.setdefault("current", update.version())
        return json.dumps(d, ensure_ascii=False)

    @Slot()
    def checkUpdate(self):
        if self._update_checking:
            return
        self._update_checking = True
        self.updateChanged.emit()
        self._thread(lambda: self._updateDone.emit(update.check()))

    def _on_update(self, info):
        self._update_checking = False
        self._update = info
        self.updateChanged.emit()
        key = tuple(c.get("id") or c.get("title") for c in info.get("changes") or [])
        if info.get("available") and key not in self._update_seen:
            self._update_seen.add(key)
            n = len(info["changes"])
            self.updateFound.emit(i18n.t("GoblinAddon has an update ({n} new) – click Update in the list.", n=n))

    @Slot(result=str)
    def updatePlan(self):
        """Planen (källkoden): JSON {ok, text}. Ändrar inget."""
        p = update.plan(self._update if self._update.get("kind") == "git" else None)
        return json.dumps({"ok": p.ok, "text": release.describe(p)}, ensure_ascii=False)

    @Slot()
    def applyUpdate(self):
        """Kör planen (git pull --ff-only) i en tråd → updateApplied {ok, log, pip}."""
        def work():
            p = update.plan(self._update if self._update.get("kind") == "git" else None)
            rc, before, _ = update._git("rev-parse", "HEAD", timeout=10)
            try:
                log = release.execute(p, None)
                pip = rc == 0 and update.requirements_changed(before)
                self.updateApplied.emit(json.dumps({"ok": True, "log": log, "pip": pip,
                                                    "command": proc.pip_command("-r", os.path.join(update.HERE, "requirements.txt"))}))
            except Exception as e:  # noqa: BLE001 – StepError/RuntimeError/OSError: visas i rutan
                self.updateApplied.emit(json.dumps({"ok": False, "log": str(e)}))
        self._thread(work)

    @Slot()
    def restartApp(self):
        """Starta om efter uppdateringen: samma program med samma argument, sedan stängs det här."""
        from PySide6.QtCore import QProcess  # noqa: PLC0415
        args = sys.argv[1:] if update.frozen() else [os.path.abspath(sys.argv[0]), *sys.argv[1:]]
        if QProcess.startDetached(sys.executable, args):
            QGuiApplication.quit()

    @Slot()
    def openUpdateDownload(self):
        url = self._update.get("url")
        if url:
            QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def editorApi(self):
        """Editorn vill ha API-utdraget → apiData (läses i en tråd första gången, sedan från minnet)."""
        if self._api_json is not None:
            self.apiData.emit(self._api_json)
            return

        def work():
            try:
                j = wowapi.editor_json()
            except Exception:  # noqa: BLE001
                j = ""
            self._api_json = j
            self.apiData.emit(j)
        self._thread(work)

    # ── registret och status ──
    @Property(str, notify=setupChanged)
    def interface(self):
        return str(self.interface_ or "")

    @Property(str, notify=setupChanged)
    def wowLine(self):
        if not self.version:
            return i18n.t("Cannot find the game's .build.info")
        return f"WoW {'.'.join(self.version.split('.')[:3])} · Interface {self.interface_}"

    @Property(str, notify=statusChanged)
    def addons(self):
        return json.dumps([{**self._status[a.name], "bugs": len(self._bugs.get(a.name, []))}
                           for a in self.reg.addons], ensure_ascii=False)

    # ── Lua-felen från spelet (bugs.py, BugSack) ──
    def _check_bugs(self, force=False):
        stamp = bugs.stamp(self.reg.wow_root)
        if stamp == self._bugs_stamp and not force:
            return
        self._bugs_stamp = stamp
        wow, addons = self.reg.wow_root, list(self.reg.addons)

        def work():
            try:
                data = bugs.per_addon(wow, addons)
            except Exception:  # noqa: BLE001 – en trasig fil får inte stoppa fönstret
                data = {}
            self._bugsDone.emit(json.dumps(data, ensure_ascii=False), stamp)
        self._thread(work)

    def _on_bugs(self, data, stamp):
        new = json.loads(data)
        if new != self._bugs:
            self._bugs = new
            self.bugsChanged.emit()
            self.statusChanged.emit()

    def _check_build(self):
        stamp = build.stamp(self.reg.wow_root)
        if stamp is None or stamp == self._build_stamp:
            return
        self._build_stamp = stamp
        wow, product, addons = self.reg.wow_root, self.reg.product, list(self.reg.addons)

        def work():
            try:
                v, i = toc.read_build(wow, product)
                n = len(release.toc_plan(addons, i)) if i else 0
            except Exception:  # noqa: BLE001 – en halvskriven fil under uppdateringen: nästa koll tar den
                self._build_stamp = None
                return
            self._buildDone.emit(v or "", i or 0, n)
        self._thread(work)

    def _on_build(self, version, interface, lacking):
        if not version:
            return
        if version != self.version:
            changed_patch = interface != self.interface_
            self.version, self.interface_ = version, interface
            self.setupChanged.emit()   # wowLine, interface
            if changed_patch:
                self.refresh(False)    # toc-läget per addon
                QTimer.singleShot(1000, self._start_wowapi)   # efter API-kollen om den startar (samma källor)
        self._lacking = lacking
        if os.environ.get("GOBLINADDON_SHOT"):   # provbild: läser bara, ingen hämtning eller notis
            return
        res = apicheck.load()
        if apicheck.available() and (not res or res.get("interface") != interface):
            # ny patch (eller första gången): hämta API:t igen bara om det finns en äldre kontroll att jämföra med
            self._start_api_check(fetch=res is not None, notify=True)
        else:
            self._maybe_notify(res)

    # ── API-kollen (apicheck.py) och AI-rapporten (patchreport.py), visas i patchrutan ──
    def _current(self, d):
        return d if d and d.get("interface") == self.interface_ else None

    def _maybe_notify(self, res):
        affected = len(apicheck.affected(self._current(res)))
        if build.should_notify(self.interface_, self._lacking, affected):
            title, body = build.message(self.version, self.interface_, self._lacking, affected)
            if not build.notify(title, body, on_open=self._notifyOpen.emit):
                self._tray_notify(title, body)
            build.set_notified(self.interface_)
            self.newBuild.emit(f"{title} · {body}")

    def _tray_notify(self, title, body):
        """Notisen med Qt (Windows, Mac, Linux utan notify-send): en ikon i systemfältet som visar meddelandet.
        Klick på notisen eller ikonen → patchrutan; ikonen försvinner då (eller efter en stund)."""
        from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: PLC0415
        if not isinstance(QApplication.instance(), QApplication) or not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        if getattr(self, "_tray", None) is None:
            from PySide6.QtGui import QIcon  # noqa: PLC0415
            self._tray = QSystemTrayIcon(QIcon(build.ICON))
            self._tray.setToolTip("GoblinAddon")
            self._tray.messageClicked.connect(self._tray_open)
            self._tray.activated.connect(lambda _reason: self._tray_open())
        self._tray.show()
        self._tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 15000)
        QTimer.singleShot(10 * 60 * 1000, self._tray.hide)   # ingen klick: bort efter tio minuter
        return True

    def _tray_open(self):
        if getattr(self, "_tray", None) is not None:
            self._tray.hide()
        self._notifyOpen.emit("")

    def _on_notify_open(self, token):
        if token:   # Wayland: Qt använder den vid requestActivate
            os.environ["XDG_ACTIVATION_TOKEN"] = token
        self.openPatch.emit()

    def _start_api_check(self, fetch=True, notify=False):
        if self._api_running or not apicheck.available() or not self.interface_:
            return
        self._api_running = True
        self.apiCheckChanged.emit()
        addons, iface, adir = list(self.reg.addons), self.interface_, self.reg.addons_dir

        def work():
            try:
                res = apicheck.run(addons, iface, fetch, adir)
            except Exception as e:  # noqa: BLE001
                res = {"interface": iface, "error": str(e), "addons": {}}
            self._apiDone.emit(res, notify)
        self._thread(work)

    def _on_api_done(self, res, notify):
        self._api_running = False
        self.apiCheckChanged.emit()
        self._api_json = None   # API-kollen kan ha hämtat indexet på nytt: editorerna får det nya
        self.editorApi()
        self._start_wowapi()
        if notify:
            self._maybe_notify(res)

    @Slot()
    def recheckApi(self):
        self._start_api_check(fetch=True)

    @Slot()
    def askPatchReport(self):
        if self._report_run or not self.interface_:
            return
        addons = list(self.reg.addons)
        dirs = []
        for a in addons:
            if a.workdir not in dirs and os.path.isdir(a.workdir):
                dirs.append(a.workdir)
        prompt = patchreport.prompt(addons, self.version, self.interface_, self._current(apicheck.load()))
        cwd = os.path.dirname(registry.REGISTRY or "") or setup.STATE_DIR
        self._report_step = ""
        self._report_run = claude_run.Run(
            prompt, cwd,
            on_text=lambda t: self._reportStep.emit(t.strip().splitlines()[0][:120] if t.strip() else ""),
            on_tool=lambda t: self._reportStep.emit(t[:120]),
            on_done=lambda r, res, err: self._reportDone.emit(res, err or ""),
            read_only=True, add_dirs=dirs).start()
        self.apiCheckChanged.emit()

    @Slot()
    def stopPatchReport(self):
        if self._report_run:
            self._report_run.stop()

    def _on_report_step(self, t):
        self._report_step = t
        self.apiCheckChanged.emit()

    def _on_report_done(self, result, err):
        self._report_run = None
        if not err and result and result.get("is_error"):
            err = str(result.get("result"))[:300]
        text = "" if err else (result or {}).get("result", "")
        patchreport.result(self.interface_, text, [a.name for a in self.reg.addons], err)
        self.apiCheckChanged.emit()

    def _fix_targets(self):
        """Addons som rättningen körs för: de som berörs enligt kollen och/eller rapporten, annars alla."""
        check, rep = self._current(apicheck.load()), self._current(patchreport.load())
        if not check and not (rep and rep.get("affected") is not None):
            return list(self.reg.addons)
        names = set(apicheck.affected(check)) | set((rep or {}).get("affected") or [])
        return [a for a in self.reg.addons if a.name in names]

    @Property(str, notify=apiCheckChanged)
    def apiCheck(self):
        return json.dumps({"available": apicheck.available(), "running": self._api_running,
                           "reportRunning": self._report_run is not None,
                           "targets": [a.name for a in self._fix_targets()], "all": len(self.reg.addons)})

    @Property(str, notify=bugsChanged)
    def bugs(self):
        return json.dumps(self._bugs, ensure_ascii=False)

    @Slot(str)
    def bugsAsk(self, name):
        """Skickar felen till den valda AI:n i addonens chatt."""
        errs = self._bugs.get(name)
        if errs and name not in self._runs:
            self.send(name, bugs.prompt(name, errs))

    # ── uppladdningen till CurseForge på GitHub (package.build_status) ──
    @Slot(str)
    def watchBuild(self, name):
        """Efter Släpp: följer release-workflown på GitHub tills den är klar (högst 20 minuter, i en tråd)."""
        a = self._addon(name)
        if not a or not a.release or not a.repo:
            return

        def work():
            time.sleep(8)   # GitHub hinner starta körningen efter taggen
            end = time.time() + 20 * 60
            while time.time() < end:
                b = package.build_status(a)
                self._ciDone.emit(name, b)
                if b and b["state"] != "running":
                    return
                time.sleep(20)
        self._thread(work)

    def _on_ci(self, name, b):
        self._builds[name] = b
        if name in self._status:
            self._status[name]["build"] = b
            self.statusChanged.emit()

    @Slot()
    def openZipFolder(self):
        """Mappen där zip-filerna hamnar (package.zip_dir)."""
        d = package.zip_dir()
        if os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    @Slot(str)
    def openUrl(self, url):
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))

    # ── tillägg till någon annans addon (basedon.py) ──
    @Slot()
    def baseScan(self):
        """Ny addon → Bygger på …: de installerade addonsen i AddOns (mappnamn + titel), i en tråd."""
        def work():
            out = []
            try:
                base = self.reg.addons_dir
                for f in sorted(os.listdir(base), key=str.lower):
                    p = os.path.join(base, f)
                    if f.startswith((".", "Blizzard_")) or not os.path.isdir(p):
                        continue
                    tocs = [t for t in os.listdir(p) if t.lower().endswith(".toc")]
                    if not tocs:
                        continue
                    title = ""
                    try:
                        m = re.search(r"^##\s*Title\s*:\s*(.+?)\s*$", toc.read(os.path.join(p, tocs[0])), re.M)
                        title = re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", m.group(1)) if m else ""
                    except OSError:
                        pass
                    out.append({"folder": f, "title": title or f})
            except OSError:
                pass
            self.baseScanned.emit(json.dumps(out, ensure_ascii=False))
        self._thread(work)

    @Slot(str)
    def baseCheck(self, name):
        """Originalet har uppdaterats: AI:n kollar tillägget mot ändringarna, sedan blir det nya den kollade."""
        a = self._addon(name)
        st = (self._status.get(name) or {}).get("base")
        if not a or not st or name in self._runs:
            return

        def work():
            diff = basedon.diff_text(self.reg.addons_dir, a.builds_on)
            basedon.snapshot(self.reg.addons_dir, a.builds_on)
            self._baseReady.emit(name, basedon.prompt(a, a.builds_on, st, diff))
        self._thread(work)

    def _on_base_ready(self, name, text):
        a = self._addon(name)
        if a and name not in self._runs:
            self.start_claude(a, text, show_prompt=i18n.t("Check {name} against the new {base}.", name=name, base=a.builds_on))
        self.refresh_one(name)

    @Slot(str)
    def baseSeen(self, name):
        """Originalets nya version räknas som kollad (kopian läses om), utan AI."""
        a = self._addon(name)
        if not a or not a.builds_on:
            return

        def work():
            basedon.snapshot(self.reg.addons_dir, a.builds_on)
            self._baseSeenDone.emit(name)
        self._thread(work)

    @Slot(str, result=str)
    def lintRows(self, name):
        """Felkollens varningar för listan (wowcheck.parse på luacheck-texten i statusen)."""
        st = self._status.get(name) or {}
        return json.dumps(wowcheck.parse(st.get("luacheckText") or ""), ensure_ascii=False)

    @Slot(str)
    def lintAsk(self, name):
        """Skickar felkollens varningar till den valda AI:n i addonens chatt."""
        text = (self._status.get(name) or {}).get("luacheckText")
        if text and name not in self._runs:
            self.send(name, wowcheck.prompt(name, text))

    @Slot(str)
    def bugsDismiss(self, name):
        """Döljer felen som finns nu (BugSacks fil rörs inte; nya fel syns igen)."""
        errs = self._bugs.get(name)
        if errs:
            bugs.dismiss(name, max(e["time"] for e in errs))
            self._check_bugs(force=True)

    @Property(str, notify=busyChanged)
    def busy(self):
        return json.dumps(sorted(self._busy))

    @Slot(bool)
    def refresh(self, fetch=False):
        self._refresh([a for a in self.reg.addons if a.name not in self._busy], fetch)

    def _refresh(self, addons, fetch):
        if not addons:
            return
        if fetch:
            self._fetching = True
        self._busy.update(a.name for a in addons)
        self.busyChanged.emit()

        def work():
            for a in addons:
                try:
                    st = gitinfo.status(a, self.interface_, do_fetch=fetch)
                except Exception as e:  # noqa: BLE001
                    st = gitinfo.Status(error=str(e)[:80])
                d = status_dict(a, st)
                try:   # biblioteken som saknas; uppladdningen på GitHub bara när det hämtas (nätet)
                    d["libsMissing"] = package.libs_missing(a) if not st.error else []
                    if fetch:
                        self._builds[a.name] = package.build_status(a)
                except Exception:  # noqa: BLE001
                    d["libsMissing"] = []
                d["build"] = self._builds.get(a.name)
                try:   # tillägg till någon annans addon: har originalet uppdaterats sedan det kollades?
                    d["base"] = basedon.state(self.reg.addons_dir, a)
                except Exception:  # noqa: BLE001
                    d["base"] = None
                if d["libsMissing"]:
                    d["dot"] = "bad"
                self._statusDone.emit(a.name, json.dumps(d, ensure_ascii=False))
        threading.Thread(target=work, daemon=True).start()

    def _on_status(self, name, data):
        self._status[name] = json.loads(data)
        self._busy.discard(name)
        if not self._busy and self._fetching:
            self._fetching = False
            self._fetched = time.time() * 1000
            self.fetchedChanged.emit()
        self.statusChanged.emit()
        self.busyChanged.emit()

    def _addon(self, name):
        return next((a for a in self.reg.addons if a.name == name), None)

    # ── ikonerna (toc IconTexture → state/icons/<addon>.png), i en tråd ──
    @Property(str, notify=iconsChanged)
    def icons(self):
        return json.dumps(self._icons, ensure_ascii=False)

    def load_icons(self, addons=None):
        addons = list(addons or self.reg.addons)

        def work():
            out = {}
            for a in addons:
                try:
                    p = icons.png(a)
                except Exception:  # noqa: BLE001 – en trasig bild = monogram
                    p = ""
                if p:
                    out[a.name] = QUrl.fromLocalFile(p).toString()
            self._iconsDone.emit(json.dumps(out))
        self._thread(work)

    def _on_icons(self, data):
        self._icons.update(json.loads(data))
        self.iconsChanged.emit()

    # ── vad Claude gör just nu, och när det hämtades ──
    @Property(str, notify=activityChanged)
    def activity(self):
        return json.dumps(self._activity, ensure_ascii=False)

    @Property(float, notify=fetchedChanged)
    def fetchedAt(self):
        return float(self._fetched)

    @Property(str, notify=patchLineChanged)
    def patchProgress(self):
        cur = self._patch_line.split(":", 1)[1].split("(")[0].strip() if self._patch_line else ""
        return json.dumps({"total": self._patch_total, "left": len(self._queue), "current": cur})

    # ── chatten med Claude (claude_run, en session per addon) ──
    @Property(str, notify=chatChanged)
    def chats(self):
        return json.dumps(self._chats, ensure_ascii=False)

    @Property(str, notify=runningChanged)
    def running(self):
        return json.dumps(sorted(self._runs))

    @Slot(str, str, str)
    def chatAdd(self, name, kind, text):
        if name not in self._open:
            self._open.add(name)
            chatlog.session_header(name)
        self._chats.setdefault(name, []).append([kind, text])
        if name in self._activity and kind in ("tool", "claude"):
            self._activity[name]["last"] = text.splitlines()[0][:120] if kind == "tool" else "skriver …"
            self.activityChanged.emit()
        chatlog.write(name, kind, text)
        self.chatChanged.emit()

    @Slot(str, result=str)
    def history(self, name):
        return json.dumps(chatlog.history(name), ensure_ascii=False)

    # ── AI-valet (ai.py): leverantör, modell, effort – gäller nästa meddelande ──
    @Property(str, notify=aiChanged)
    def aiChoice(self):
        d = ai.load()
        return json.dumps({**d, "label": ai.label(d), "providers": ai.providers(d)}, ensure_ascii=False)

    def _refresh_models(self, provs=tuple(ai.CATALOGS)):
        """ChatGPT:s och Geminis modeller ur CLI:erna (ai.refresh_models) – i en tråd, listan uppdateras när den är klar."""
        done = self._modelsDone
        threading.Thread(target=lambda: done.emit(any([ai.refresh_models(p) for p in provs])), daemon=True).start()

    def _on_models(self, changed):
        if changed:
            self.aiChanged.emit()

    @Property(str, notify=aiChanged)
    def aiName(self):
        """Namnet på den valda AI:n (leverantörstabellen i ai.py), till texterna i fönstret."""
        d = ai.load()
        return ai.PROVIDERS[d["provider"]]["name"]

    @Slot(str, str)
    def setAi(self, key, value):
        before = ai.load()["provider"]
        d = ai.save(key, value)
        if key == "provider" and d["provider"] != before:   # egen session per leverantör: chatten börjar om
            for name, rows in list(self._chats.items()):
                if rows and name not in self._runs:
                    self.chatAdd(name, "info", i18n.t("Now {ai} – a new chat starts.", ai=ai.PROVIDERS[d["provider"]]["name"]))
            self.workModeChanged.emit()
            if d["provider"] in ai.CATALOGS:
                self._refresh_models((d["provider"],))
        self.aiChanged.emit()

    # ── Inställningar: accent, stil och glasets toning (look.py → state/settings.json) – gäller direkt ──
    @Property(str, notify=lookChanged)
    def lookChoice(self):
        return json.dumps(look.choice(), ensure_ascii=False)

    @Slot(str, str)
    def setLook(self, key, value):
        if look.set_choice(key, value):
            if self.look_check:
                self.look_check()
            self.lookChanged.emit()

    # ── listan till vänster ihopfälld till en ikonremsa (sparas i state/settings.json) ──
    sideChanged = Signal()

    @Property(bool, notify=sideChanged)
    def sideCollapsed(self):
        return bool(look.settings().get("side_collapsed"))

    @Slot(bool)
    def setSideCollapsed(self, v):
        look.save_settings(side_collapsed=bool(v))
        self.sideChanged.emit()

    @Slot(str, str)
    def send(self, name, text):
        a = self._addon(name)
        text = text.strip()
        if a and text and name not in self._runs:
            self.start_claude(a, text)

    def start_claude(self, a, prompt, extra_args=(), show_prompt=None, on_finished=None):
        if a.name not in self._started:
            # Varje programstart = ny session (som /clear); den gamla chatten blir bara historik.
            self._started.add(a.name)
            claude_run.set_session(a.name, None)
        self.chatAdd(a.name, "you", show_prompt or prompt)
        n = a.name
        add_dirs = []
        if a.builds_on:   # tillägg: kopian av originalets kod att läsa (basedon.py), aldrig originalet självt
            ref = basedon.ref_dir(a.builds_on)
            if os.path.isdir(ref):
                add_dirs.append(ref)
                if not claude_run.get_session(n):   # ny session: var originalet finns och reglerna
                    prompt = basedon.note(a) + prompt
        run = claude_run.Run(
            prompt, a.workdir, session=claude_run.get_session(n), add_dirs=add_dirs,
            on_text=lambda t: self._chatAdd.emit(n, "claude", t),
            on_tool=lambda t: self._chatAdd.emit(n, "tool", t),
            on_done=lambda r, res, err: self._runDone.emit(n, r, res, err or ""),
            extra_args=extra_args or claude_run.NO_GIT_WRITES)
        run.ai_label = ai.label()
        self._runs[n] = run
        self._finished[n] = on_finished
        self._activity[n] = {"since": time.time() * 1000, "last": "startar …"}
        self.activityChanged.emit()
        self.runningChanged.emit()
        run.start()

    def _on_run_done(self, name, run, result, err):
        self._runs.pop(name, None)
        self._activity.pop(name, None)
        self.activityChanged.emit()
        on_finished = self._finished.pop(name, None)
        if run.session:
            claude_run.set_session(name, run.session)
        if err:
            self.chatAdd(name, "error", err)
        elif result and result.get("is_error"):
            self.chatAdd(name, "error", str(result.get("result")))
        elif result:
            secs = (result.get("duration_ms") or 0) / 1000
            self.chatAdd(name, "tool", i18n.t("done") + f" ({secs:.0f} s"
                         + f", {getattr(run, 'ai_label', '')})")
        self.runningChanged.emit()
        self.refresh_one(name)
        if on_finished:
            on_finished()

    @Slot(str)
    def stop(self, name):
        run = self._runs.get(name)
        if run:
            run.stop()
        if self._queue:
            self._queue.clear()
            self._set_patch_line("")

    @Slot(str)
    def newChat(self, name):
        if name in self._runs:
            return
        claude_run.set_session(name, None)
        self._started.add(name)
        self._open.discard(name)
        self._chats[name] = []
        self.chatChanged.emit()

    @Slot(str)
    def refresh_one(self, name):
        a = self._addon(name)
        if a and name not in self._busy:
            self._refresh([a], False)

    # ── popuperna: planer (räknas ut → visas → körs exakt så), allt i trådar ──
    def _accent_hex(self):
        try:
            return look.current_accent()["errorBright"]
        except Exception:  # noqa: BLE001
            return "#F07A6A"

    def _accent_text(self):
        try:
            return look.current_accent()["text"]
        except Exception:  # noqa: BLE001
            return "#E6ECF5"

    def _thread(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    @Slot(str, str, str, result=int)
    def makePlan(self, kind, name, params):
        """kind = push | release | newaddon | removeaddon | rollback | dropunreleased | curseforge | tocadd | tocremove | newfile | replace. Svar via planReady(token, json)."""
        self._token += 1
        token = self._token
        self._plan = None
        p = json.loads(params or "{}")
        addon = self._addon(name)

        def work():
            try:
                if kind == "push":
                    msg = (p.get("message") or "").strip() if p.get("commit") or not addon.repo else None
                    plan = release.push_plan(addon, msg)
                    if addon.repo and p.get("commit") and not msg:
                        plan.blockers.append("Skriv ett commitmeddelande (eller bocka ur commit).")
                    a = addon
                elif kind == "release":
                    plan = release.release_plan(addon, p.get("part", "patch"),
                                                changelog.parse_draft(p.get("draft", "")))
                    a = addon
                elif kind == "tocadd":
                    plan = tocedit.add_plan(addon, p.get("file", ""), p.get("toc"), p.get("after"))
                    a = addon
                elif kind == "newfile":
                    plan = tocedit.newfile_plan(addon, p.get("file", ""), bool(p.get("addToc")), p.get("toc"),
                                                p.get("after"))
                    a = addon
                elif kind == "replace":
                    plan = search.replace_plan(addon, p.get("query", ""), p.get("replace", ""), bool(p.get("case")),
                                               bool(p.get("regex")), bool(p.get("word")))
                    a = addon
                elif kind == "tocremove":
                    plan = tocedit.remove_plan(addon, p.get("file", ""))
                    a = addon
                elif kind == "import":
                    plan = importer.plan(self.reg, getattr(self, "_import_scan", None) or {"addons": []},
                                         p.get("repos") or [])
                    a = importer.Target
                elif kind == "zip":
                    plan, a = package.zip_plan(addon), addon
                elif kind == "adopt":
                    plan, a = adopt.plan(self.reg, p.get("folder", ""))
                elif kind == "curseforge":   # token går aldrig genom programmet (användaren lägger in den på GitHub)
                    plan = curseforge.plan(addon, p.get("project", ""))
                    a = addon
                elif kind == "dropunreleased":
                    plan = dropunreleased.plan(addon)
                    a = addon
                elif kind == "rollback":
                    plan = rollback.plan(addon, p.get("sha", ""))
                    a = addon
                elif kind == "removeaddon":
                    plan, a = removeaddon.plan(self.reg, addon, bool(p.get("deleteFiles")))
                elif kind == "newaddon":
                    plan, a = newaddon.plan(self.reg, p.get("name", ""), p.get("title", ""), p.get("notes", ""),
                                            p.get("slug", ""), self.interface_,
                                            notes_file=bool(p.get("notesFile")), builds_on=p.get("buildsOn", ""),
                                            optional=bool(p.get("optional")))
                else:
                    raise ValueError(kind)
                text = release.describe(plan, a)
                self._planDone_internal(token, plan, a)
                out = {"ok": plan.ok, "text": text, "html": popdata.plan_html(text, self._accent_hex())}
            except Exception as e:  # noqa: BLE001 – visa felet i stället för att krascha fönstret
                out = {"ok": False, "html": popdata.plan_html(i18n.t("Could not work out the plan") + f"\n\n  ✗ {e}",
                                                              self._accent_hex())}
            self.planReady.emit(token, json.dumps(out, ensure_ascii=False))
        self._thread(work)
        return token

    def _planDone_internal(self, token, plan, addon):
        if token == self._token:
            self._plan = (token, plan, addon)

    @Slot(int)
    def runPlan(self, token):
        if not self._plan or self._plan[0] != token or not self._plan[1].ok:
            return
        _, plan, addon = self._plan
        self._plan = None

        def work():
            try:
                log, err = release.execute(plan, addon), False
            except Exception as e:  # noqa: BLE001
                log, err = str(e), True
            self.planDone.emit(token, json.dumps({"ok": not err, "title": plan.title, "name": addon.name,
                                                  "reload": bool(getattr(plan, "reload", False)),
                                                  "log": log, "html": popdata.plan_html(log, self._accent_hex())},
                                                 ensure_ascii=False))
        self._thread(work)

    @Slot(str)
    def planFinished(self, data):
        """Från QML när planDone kommit: chattraden, ny status, ny addon in i listan."""
        d = json.loads(data)
        if d.get("reload"):   # Hämta från GitHub: många nya addons – läs om registret
            self._reload()
            return
        name = d["name"]
        if not self._addon(name):
            a = registry.load().get(name)
            if a:
                self.reg.addons.append(a)
                self._status[name] = {"name": name, "loaded": False, "dot": "", "release": a.release,
                                      "workdir": a.workdir, "repo": a.repo}
                self._chats[name] = []
                self.statusChanged.emit()
                self.addonAdded.emit(name)
                self.load_icons([a])
        if self._addon(name):
            self.chatAdd(name, "info", f"{d['title']}: " + (i18n.t("done") if d["ok"] else i18n.t("failed")) + "\n" + d["log"])
            self.refresh_one(name)

    @Slot(str, str, result=str)
    def tocAddInfo(self, name, rel):
        """Dialogen Lägg till i toc: vilka toc-filer, raden som skrivs och filraderna (att välja plats bland)."""
        a = self._addon(name)
        return json.dumps(tocedit.add_info(a, tocedit.clean_rel(rel)) if a else {"tocs": [], "error": "no addon"},
                          ensure_ascii=False)

    @Slot(str, result=str)
    def curseforgeInfo(self, name):
        """CurseForge-guiden: repots sida på GitHub för en ny hemlighet och hemlighetens namn."""
        a = self._addon(name)
        repo = a.repo if a else ""
        return json.dumps({"repo": repo, "secret": curseforge.SECRET,
                           "url": curseforge.secret_url(repo) if repo else ""}, ensure_ascii=False)

    @Slot(str, result=str)
    def pushInfo(self, name):
        a = self._addon(name)
        tracked, untracked = gitinfo.dirty(a)
        if not a.repo:   # bara på datorn: "Spara version" av allt som ändrats
            return json.dumps({"local": True, "tracked": tracked + untracked, "commit": True, "message": ""},
                              ensure_ascii=False)
        only_toc = bool(tracked) and all(f.endswith(".toc") for f in tracked)
        msg = (f"Support patch {'.'.join(self.version.split('.')[:3])} ({self.interface_})"
               if only_toc and self.version else "")
        return json.dumps({"tracked": tracked, "commit": only_toc, "message": msg}, ensure_ascii=False)

    @Slot(str, result=str)
    def releaseInfo(self, name):
        a = self._addon(name)
        old = gitinfo.current_version(a)
        info = {"old": old, "bump": {k: release.bump(old, k) for k in ("patch", "minor", "major")},
                "files": [c["file"] for c in a.changelogs], "draft": "", "note": "", "suggest": False}
        if a.changelogs:
            first = a.changelogs[0]
            items = []
            if first["style"] == "txt-underline-unreleased":
                items = changelog.unreleased(toc.read(a.path(first["file"])))
            if items:
                info["draft"] = changelog.format_draft(items)
                info["note"] = i18n.t("The text is taken from Unreleased.")
            else:
                st = self._status.get(name, {})
                info["suggest"] = bool(st.get("sinceTag"))
        return json.dumps(info, ensure_ascii=False)

    @Slot(str)
    def suggestChangelog(self, name):
        a = self._addon(name)

        def work():
            try:
                tag = gitinfo.last_tag(a)
                commits = gitinfo.commit_bodies_since(a, tag)
                cl = a.changelogs[0]
                example = changelog.latest_entry_example(cl["style"], toc.read(a.path(cl["file"])))
                prompt = (
                    f"Write the changelog entries for the next version of the WoW addon {a.name}, from the commits "
                    f"since {tag or 'the start'}. Write for players: what is noticeable in the game, no internal "
                    "details, no Co-Authored-By. Same tone and language as the previous entry below. Merge what "
                    "belongs together; at most 6 entries.\n\nAnswer ONLY with the lines, one per entry, in the form\n"
                    "fixed: <text>\nadded: <text>\nchanged: <text>\n\n"
                    f"Previous entry (style sample):\n{example}\n\nThe commits:\n{commits[:12000]}"
                )
                text = changelog.format_draft(changelog.parse_draft(claude_run.ask_once(prompt, a.workdir)))
                self.suggestDone.emit(name, text, "")
            except Exception as e:  # noqa: BLE001
                self.suggestDone.emit(name, "", str(e)[:200])
        self._thread(work)

    @Slot(str, result=str)
    def defaultSlug(self, name):
        return newaddon.default_slug(name.strip())

    @Slot(str)
    def recentDiff(self, name):
        a = self._addon(name)
        self._thread(lambda: self.recentReady.emit(name, popdata.recent_html(gitinfo.recent(a, 3),
                                                                             self._accent_text())))

    @Slot(str)
    def fileList(self, name):
        """Fliken Filer: vad toc-filerna laddar, saknade och oladdade filer (tocfiles.files) → filesReady."""
        a = self._addon(name)
        if not a:
            return

        def work():
            try:
                d = tocfiles.files(a)
            except Exception as e:  # noqa: BLE001
                d = {"error": str(e)[:300]}
            self.filesReady.emit(name, json.dumps(d, ensure_ascii=False))
        self._thread(work)

    @Slot(str, str)
    def readFile(self, name, rel):
        """Läsvyn: filens text (+ senaste commit om den är ändrad) → fileReady."""
        a = self._addon(name)
        if not a:
            return

        def work():
            try:
                d = editor.read(a, rel)
            except Exception as e:  # noqa: BLE001
                d = {"path": rel, "error": str(e)[:300]}
            self.fileReady.emit(name, rel, json.dumps(d, ensure_ascii=False))
        self._thread(work)

    @Slot(str, str, int, result=str)
    def openFile(self, name, rel, line):
        """Öppnar filen i den valda editorn (startar den bara). "" = ok, annars felet."""
        a = self._addon(name)
        return editor.open_file(a, rel, line) if a else "no addon"

    @Slot(str, str, str, str, str, bool)
    def saveFile(self, name, rel, text, base_hash, encoding, force):
        """Editorn: sparar det användaren skrivit (editor.save, i tråd) → fileSaved; sedan läses läget om."""
        a = self._addon(name)
        if not a:
            return

        def work():
            try:
                d = editor.save(a, rel, text, base_hash, encoding, force)
            except Exception as e:  # noqa: BLE001
                d = {"ok": False, "error": str(e)[:300]}
            self.fileSaved.emit(name, rel, json.dumps(d, ensure_ascii=False))
        self._thread(work)

    @Slot(str, str, str, int)
    def lintFile(self, name, rel, text, version):
        """Editorn: felen på raderna – luacheck på texten som den står (i tråd) + anrop till API som inte finns
        (apicalls) + Lua-felen från spelet → problemsReady; sedan addonens egna funktioner → symbolsReady.
        version = textens version i editorn (svar på en äldre text släpps där)."""
        a = self._addon(name)
        if not a:
            return
        errs = list(self._bugs.get(name, []))
        adir = self.reg.addons_dir

        def work():
            try:
                calls = apicalls.check(a, rel, text, adir)
                at = {(p["line"], p["col"]) for p in calls}   # samma namn: API-raden säger mer än luacheck W113
                lint = [p for p in editor.lint(a, rel, text) if not (p["code"] == "W113" and (p["line"], p["col"]) in at)]
                d = editor.bug_marks(a, rel, errs) + lint + calls
            except Exception:  # noqa: BLE001
                d = []
            self.problemsReady.emit(name, rel, version, json.dumps(d, ensure_ascii=False))
            if rel.lower().endswith(".lua"):
                try:
                    syms = symbols.table(a, rel, text)
                except Exception:  # noqa: BLE001
                    syms = None
                if syms is not None:
                    out = json.dumps(syms, ensure_ascii=False, separators=(",", ":"))
                    # samma som förra gången (man skrev inuti en funktion): skickas inte igen (stor addon ≈ 200 kB)
                    # – men en annan fil i editorn eller en ny sida behöver dem: nyckeln är (addon, fil)
                    if self._last_syms.get((name, rel)) != out:
                        self._last_syms = {(name, rel): out}
                        self.symbolsReady.emit(name, rel, out)
        self._thread(work)

    @Slot(str, str, str, result=int)
    def searchFiles(self, name, query, opts):
        """Sök i addonens alla filer (i tråd) → searchReady(addon, nummer, json). opts = json {case, regex, word}.
        Svar på en äldre sökning släpps i QML (numret)."""
        self._search_seq += 1
        seq = self._search_seq
        a = self._addon(name)
        o = json.loads(opts or "{}")

        def work():
            try:
                d = search.find(a, query, bool(o.get("case")), bool(o.get("regex")), bool(o.get("word"))) if a else \
                    {"files": [], "total": 0, "more": False, "error": "no addon"}
            except Exception as e:  # noqa: BLE001
                d = {"files": [], "total": 0, "more": False, "error": str(e)}
            if seq == self._search_seq:
                self.searchReady.emit(name, seq, json.dumps(d, ensure_ascii=False))
        self._thread(work)
        return seq

    @Slot(str, str, str, result=str)
    def editorAsk(self, name, rel, data):
        """Editorn (högerklick): förklara / rätta / fråga om raderna → addonens chatt. data = json {kind, from, to,
        code, problems, question}. "" = skickat, "running" = AI:n arbetar redan, annars felet."""
        a = self._addon(name)
        if not a:
            return "no addon"
        if name in self._runs:
            return "running"
        try:
            d = json.loads(data)
        except ValueError:
            return "bad data"
        prompt, shown = editor.ai_prompt(rel, d)
        self.start_claude(a, prompt, show_prompt=shown)
        return ""

    @Slot(str, str, result=str)
    def fullPath(self, name, rel):
        a = self._addon(name)
        return editor.full_path(a, rel) if a else ""

    @Slot(str)
    def copyText(self, text):
        """Till urklipp (högerklicket: Kopiera sökväg)."""
        QGuiApplication.clipboard().setText(text)

    @Slot(str, str)
    def showInFolder(self, name, rel):
        """Filhanteraren med filen markerad (eller mappen); i en tråd – gdbus kan dröja. Fel → fileShown."""
        a = self._addon(name)
        if not a:
            return
        self._thread(lambda: self.fileShown.emit(name, editor.show_in_folder(a, rel)))

    @Property(str, notify=workModeChanged)
    def workMode(self):
        """"ai" = Skapa med AI (chatten först), "code" = Koda själv (editorn först). Ett val för hela fönstret."""
        return "code" if (setup.load() or {}).get("mode") == "code" else "ai"

    @Property(bool, notify=workModeChanged)
    def aiConnected(self):
        """AI inkopplad (ai.connected): i Koda själv syns chatten bredvid editorn, annars ingen chatt."""
        return ai.connected()

    @Slot(bool)
    def setAiConnected(self, on):
        ai.set_connected(on)
        self.workModeChanged.emit()

    @Property(bool, notify=workModeChanged)
    def sideChatOpen(self):
        """Koda själv med AI: chatten bredvid editorn utfälld (setup.json "sidechat", standard ja)."""
        return (setup.load() or {}).get("sidechat", True) is not False

    @Slot(bool)
    def setSideChatOpen(self, on):
        setup.save(sidechat=bool(on))
        self.workModeChanged.emit()

    @Slot(str)
    def setWorkMode(self, mode):
        setup.save(mode="code" if mode == "code" else "ai")
        self.workModeChanged.emit()

    @Property(str, notify=editorChanged)
    def editorChoice(self):
        """{editors: [{id, name}], chosen: {id, name} | null}"""
        return json.dumps({"editors": editor.editors(), "chosen": editor.chosen()}, ensure_ascii=False)

    @Property(str, constant=True)
    def luaHint(self):
        """Inställningar: lupa saknas (från källkoden) → kommandot som installerar det. JSON {} eller {command, fallback}.
        constant: lupa kan bara komma till genom att programmet startas om."""
        return json.dumps(proc.lupa_hint(), ensure_ascii=False)

    @Slot(str)
    def setEditor(self, editor_id):
        if editor.choose(editor_id):
            self.editorChanged.emit()

    @Slot(str, result=str)
    def addEditor(self, url):
        """Inställningar → Lägg till egen …: programmet användaren valt (fil-URL eller sökväg). JSON {ok, id, name, error}."""
        r = editor.add_custom(self.localPath(url))
        if r["ok"]:
            self.editorChanged.emit()
        return json.dumps(r, ensure_ascii=False)

    @Slot(str)
    def removeEditor(self, editor_id):
        editor.remove_custom(editor_id)
        self.editorChanged.emit()

    # ── patchuppdateringen: toc i alla (skript) + Claude-koll per addon, ingen tagg ──
    @Property(str, notify=patchLineChanged)
    def patchLine(self):
        return self._patch_line

    def _set_patch_line(self, t):
        self._patch_line = t
        self.patchLineChanged.emit()

    @Slot(result=str)
    def patchPreview(self):
        plans = release.toc_plan(self.reg.addons, self.interface_)
        text = "\n\n".join(release.describe(p) for _, p in plans) or i18n.t("All toc files already have {interface}.", interface=self.interface_)
        html = popdata.plan_html(text, self._accent_hex())
        if apicheck.available():
            html = popdata.api_html(self._current(apicheck.load()), self._current(patchreport.load()),
                                    self._api_running, self._report_run is not None, self._report_step,
                                    self._accent_hex(), self.aiName, self.interface_) + html
        return json.dumps({"html": html, "count": len(plans),
                           "build": self.version or "", "max": toc.MAX_RETAIL}, ensure_ascii=False)

    @Slot(bool)
    def runPatch(self, ai):
        for addon, p in release.toc_plan(self.reg.addons, self.interface_):
            if p.blockers:
                self.chatAdd(addon.name, "info", "toc: " + "; ".join(p.blockers))
                continue
            release.write_files(p, addon)
            self.chatAdd(addon.name, "info", i18n.t("toc {interface} written in: ", interface=self.interface_) + ", ".join(p.files))
        if ai:
            self._queue = self._fix_targets()
            self._patch_total = len(self._queue)
            self._next_patch_check()
        self.refresh(False)

    def _next_patch_check(self):
        while self._queue and self._queue[0].name in self._runs:
            self._queue.pop(0)
        if not self._queue:
            self._set_patch_line("")
            return
        a = self._queue.pop(0)
        self._set_patch_line(i18n.t("Patch check: {name} ({n} left after it)", name=a.name, n=len(self._queue)))
        ver = ".".join((self.version or "").split(".")[:3])
        found = apicheck.task_lines(self._current(apicheck.load()), a.name)
        rep = self._current(patchreport.load())
        prompt = (
            f"WoW has been updated to {self.version} (patch {ver}, Interface {self.interface_}). "
            "The app has already added the toc number. Go through the addon's code for API that changed, was "
            "removed or became secret values in this patch (Blizzard's API documentation / wow-ui-source) "
            "and fix what is needed, following the repo's CLAUDE.md. Run luacheck if "
            "the repo has .luacheckrc. Do not commit, tag or push – that is done from the app after trying it in "
            "the game. End with one short line: 'Nothing needed' or what you changed and what to try."
            + ("\n\nWhat the app's script check found for this addon (can be false alarms):\n" + "\n".join(found)
               if found else "")
            + ("\n\nThe patch report for all the user's addons (look for this addon's part):\n" + rep["text"][:6000]
               if rep and rep.get("text") else "")
        )
        self.start_claude(a, prompt, show_prompt=i18n.t("Patch check {ver} ({interface})", ver=ver, interface=self.interface_),
                          extra_args=claude_run.NO_GIT_WRITES,
                          on_finished=self._next_patch_check)


def debug(*a):
    print(*a, file=sys.stderr)
