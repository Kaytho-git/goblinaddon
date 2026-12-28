"""Backend for the Qt/QML window: the registry, status per addon and the glass. The logic lives in the other
modules (gitinfo, release, newaddon, claude_run …) – only what QML needs is here."""
import json
import os
import re
import sys
import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import adopt, ai, aiskills, paste, selfupdate, basedon, apicalls, apicheck, bugs, build, changelog, chatlog, claude_run, curseforge, dropunreleased, editor, gitinfo, helper, i18n, icons, importer, livechanges, look, luarefs, newaddon, norelease, patchreport, popdata, proc, pull, quickopen, registry, release, package, removeaddon, rollback, search, setup, symbols, toc, tocedit, tocfiles, update, usage, wowapi, wowcheck


def dot(st):
    """ok / warn / bad for the menu's dot."""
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


def _no_release(d):
    """The unreleased commits marked as needing no release (norelease.py): no warning, and the dot is quiet when
    nothing else is left (unpushed or changed files still count)."""
    d["noRelease"] = norelease.quiet(d["name"], d.get("sinceTag") or [])
    if d["noRelease"] and d.get("dot") == "warn" and not d.get("unpushed") and not d.get("tracked"):
        d["dot"] = "ok"


class Backend(QObject):
    statusChanged = Signal()
    busyChanged = Signal()
    _statusDone = Signal(str, str)   # from the worker thread: name, json (runs in the GUI thread)
    chatChanged = Signal()
    usageChanged = Signal()   # tokens/context/quota (usage.py)
    _usageLive = Signal(str, int)   # the context during a run (from the run's thread)
    skillsChanged = Signal()  # the AI's skills and the New chat level in Settings (aiskills.py)
    runningChanged = Signal()
    _chatAdd = Signal(str, str, str)           # from the Claude thread: addon, kind, text
    _runDone = Signal(str, object, object, str)
    planReady = Signal(int, str)     # token, json {ok, html, text}
    planDone = Signal(int, str)      # token, json {ok, html}
    suggestDone = Signal(str, str, str)   # addon, draft, error
    recentReady = Signal(str, str)   # addon, html
    changesReady = Signal(str, str)     # addon, json [livechanges.files] or {error}
    _changesDone = Signal(str, str)
    filesReady = Signal(str, str)    # addon, json (tocfiles.files)
    fileReady = Signal(str, str, str)   # addon, file, json (editor.read)
    editorChanged = Signal()
    workModeChanged = Signal()           # also "AI connected" (aiConnected)           # mode: "ai" (Create with AI – chat first) | "code" (Code yourself – editor first)
    fileShown = Signal(str, str)      # addon, error ("" = ok) from showInFolder
    fileSaved = Signal(str, str, str)  # addon, file, json (editor.save)
    problemsReady = Signal(str, str, int, str)  # addon, file, the text's version in the editor, json (editor.lint + bug_marks)
    searchReady = Signal(str, int, str)   # addon, search number, json (search.find)
    usesReady = Signal(str, int, str)     # addon, search number, json (luarefs.uses: where a name is used)
    quickReady = Signal(str, int, str)    # addon, number, json {files, symbols} (quickopen.items)
    symbolsReady = Signal(str, str, str)  # addon, file, json (symbols.table: the addon's own functions for the editor)
    patchLineChanged = Signal()
    addonAdded = Signal(str)
    iconsChanged = Signal()
    activityChanged = Signal()
    fetchedChanged = Signal()
    aiChanged = Signal()
    _modelsDone = Signal(bool)           # from the thread: the model lists (ai.refresh_models) read (True = one of them changed)
    lookChanged = Signal()
    _iconsDone = Signal(str)
    setupChanged = Signal()
    languageChanged = Signal()
    bugsChanged = Signal()
    helperChanged = Signal()             # the helper addon's state (helper.py) for the list's info line
    _helperDone = Signal(str)
    imagesPasted = Signal(str)           # pictures pasted into the chat input (paste.py): json [{path, url, name}]
    _bugsDone = Signal(str, object)   # from the thread: json {addon: [errors]}, the files' stamp
    _buildDone = Signal(str, int, int)   # from the thread: version, interface, number of addons missing it
    newBuild = Signal(str)               # new patch while the window is open: short text for win.say
    apiCheckChanged = Signal()           # the API check/the AI report (the patch box)
    _apiDone = Signal(object, bool)      # from the thread: the result, notify afterwards
    _reportDone = Signal(object, str)    # from the AI thread: the result event, error
    _reportStep = Signal(str)
    _notifyOpen = Signal(str)            # from the notification's thread: activation token
    openPatch = Signal()                 # click on the notification → window to the front + the patch box
    wowapiChanged = Signal()             # the index (wowapi.py) is new or is being/has been fetched
    apiData = Signal(str)                # the extract for the editor (wowapi.editor_json), "" = no index
    _wowapiDone = Signal(str)
    setupScanned = Signal(str)   # json {wow: [...], tools: {...}}
    loginChecked = Signal(str, str)   # program, json setup.login_status
    importScanned = Signal(str)  # json importer.scan() or {error}
    adoptScanned = Signal(str)   # json [adopt.candidates()] or {error}
    baseScanned = Signal(str)    # json [{folder, title}] – New addon → Builds on …
    _baseReady = Signal(str, str)    # from the thread: addon, the question for the AI
    _baseSeenDone = Signal(str)
    _ciDone = Signal(str, object)   # from the thread: addon, package.build_status (the upload on GitHub)
    updateChanged = Signal()     # the update of GoblinAddon itself (update.py): checked / being checked
    _updateProgress = Signal(float, float)   # the download (selfupdate.py), from the thread
    updateProgress = Signal(float, float)    # → the Update box
    updateFound = Signal(str)    # something new was found just now (short text for win.say)
    updateApplied = Signal(str)  # json {ok, log, pip}
    _updateDone = Signal(object)

    def __init__(self):
        super().__init__()
        self._load_registry()
        self._busy = set()
        self._builds = {}       # addon → package.build_status (the latest upload on GitHub)
        self._ciDone.connect(self._on_ci)
        self._baseReady.connect(self._on_base_ready)
        self._baseSeenDone.connect(self.refresh_one)
        self._statusDone.connect(self._on_status)
        # the chat: current session per addon (the window), everything else is History in state/chats/
        self._open = set()      # addons whose current session has got its heading in the file
        self._started = set()   # addons that got a new Claude session during this program start
        self._runs = {}
        self._changes = {}   # addon → asked for again while it is being read (readChanges)
        self._changesDone.connect(self._on_changes)
        self._finished = {}
        self._chatAdd.connect(self.chatAdd)
        self._runDone.connect(self._on_run_done)
        self._usage = usage.load()                    # {addon: chat numbers, "_limits": {provider: {limits, at}}}
        self._live = {}                               # {addon: context now} while a run is going
        self._usageLive.connect(self._on_usage_live)
        self._icons = {}
        self._iconsDone.connect(self._on_icons)
        self._activity = {}      # addon → {"since": ms, "last": text} while Claude is working
        self._fetching = False
        self._fetched = 0        # ms, latest successful fetch from GitHub (0 = not during this start)
        self._patch_total = 0
        self._plan = None        # (token, plan, addon) – the plan shown last, the only one that can run
        self._token = 0
        self._queue = []         # the patch check: addons left
        self._patch_line = ""
        self.win = None
        self.engine = None
        # the Lua errors from the game (BugSack): the file is watched, read in a thread when it has changed
        self._bugs = {}
        self._helper = {}   # helper.state: shown in the list's info line (installed / update available)
        self._others = {}   # errors in other people's addons (bugs.others): {folder: {info, errors}}
        self._logs = {}     # the debug log (GoblinAddon_Log in the helper addon): {addon: [lines, newest first]}
        self._bugs_stamp = None
        self._bugsDone.connect(self._on_bugs)
        self._helperDone.connect(self._on_helper)
        self._paste = paste.Filter(self)   # Ctrl+V with a picture in the chat input
        self._paste.pasted.connect(self.imagesPasted)
        app = QGuiApplication.instance()
        if app is not None:
            app.installEventFilter(self._paste)
        threading.Thread(target=paste.cleanup, daemon=True).start()
        QTimer.singleShot(0, self._check_helper)
        self._bugs_timer = QTimer(self)
        self._bugs_timer.setInterval(3000)
        self._bugs_timer.timeout.connect(self._check_bugs)
        # the game's build (.build.info): same timer, notification on a new patch (build.py)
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
        self.look_check = None   # look.install(engine): rereads accent/look right after a choice
        # WoW's API for the editor (wowapi.py): fetched/copied in a thread at start, every 6 hours and after the patch
        self._wowapi_running = False
        self._wowapi_error = ""
        self._api_json = None
        self._search_seq = 0
        self._quick_seq = 0
        self._last_syms = {}     # (addon, file) → latest symbols.table sent to the editor
        self._wowapiDone.connect(self._on_wowapi)
        self._wowapi_timer = QTimer(self)
        self._wowapi_timer.setInterval(6 * 3600 * 1000)
        self._wowapi_timer.timeout.connect(self._start_wowapi)
        self._wowapi_timer.start()
        QTimer.singleShot(4000, self._start_wowapi)
        self._update = {}            # update.check()
        self._update_checking = False
        self._update_seen = set()    # what has already been announced (once per new thing)
        self._updateDone.connect(self._on_update)
        self._updateProgress.connect(self.updateProgress)   # queued to the GUI thread
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(3 * 3600 * 1000)   # every third hour, and at start (start_update_checks)
        self._update_timer.timeout.connect(self.checkUpdate)

    def _load_registry(self):
        self.reg = registry.load()
        self.version, self.interface_ = (toc.read_build(self.reg.wow_root, self.reg.product)
                                         if self.reg.wow_root else (None, None))
        self._status = {a.name: {"name": a.name, "loaded": False, "dot": "", "release": a.release,
                                 "workdir": a.workdir, "repo": a.repo} for a in self.reg.addons}
        self._chats = {a.name: [] for a in self.reg.addons}

    # ── the language (i18n.py): switched at once, QML's qsTr is re-evaluated ──
    @Property(str, notify=languageChanged)
    def languages(self):
        return json.dumps({"current": i18n.language(), "list": i18n.LANGUAGES}, ensure_ascii=False)

    @Slot(str)
    def setLanguage(self, lang):
        i18n.set_language(lang)
        if self.engine:
            self.engine.retranslate()
        self.languageChanged.emit()
        self.setupChanged.emit()   # wowLine etc. come from Python
        self.aiChanged.emit()

    # ── the settings and the guide at first start (setup.py) ──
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
        """Looks for WoW and checks git/claude/gh in a thread → setupScanned."""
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
            path = os.path.dirname(path)   # picked _retail_ instead of the WoW folder
        return json.dumps({"path": path, "ok": setup.is_wow(path),
                           "addons": os.path.isdir(setup.addons_dir(path))}, ensure_ascii=False)

    @Slot(str, result=str)
    def localPath(self, url):
        return QUrl(url).toLocalFile() if url.startswith("file:") else url

    @Slot(str, str, bool, str, result=str)
    def setupFinish(self, wow_root, workspace, github, provider):
        """Guide finished: saves, creates work folder/registry, the AI choice ("none" = without AI), rereads everything."""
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
        """Settings: change the WoW folder in the registry."""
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
        """Settings: GitHub for new addons (existing ones keep theirs)."""
        user = setup.github_login_now() if on else None
        setup.save(github="gh" if on else "local", **({"github_user": user} if user else {}))
        self.setupChanged.emit()

    @Slot(str)
    def openLogin(self, tool):
        """Opens a terminal with the login (gh auth login, claude auth login, codex login …)."""
        cmd = setup.login_command(tool)
        if cmd:
            setup.open_terminal(cmd)

    # ── Fetch my addons from GitHub (importer.py): read → choose → the plan ──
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
        """Add existing addon: the folders in AddOns that are not included (only reads, in a thread)."""
        def work():
            try:
                out = {"folders": adopt.candidates(self.reg)}
            except Exception as e:  # noqa: BLE001
                out = {"error": str(e)[:300]}
            self.adoptScanned.emit(json.dumps(out, ensure_ascii=False))
        self._thread(work)

    @Slot(str)
    def checkLogin(self, tool):
        """The guide after "Log in": checks only that program, in a thread → loginChecked."""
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

    # ── WoW's API for the editor (wowapi.py) ──
    def _start_wowapi(self, force=False):
        if self._wowapi_running or (self._api_running and not force):   # the API check is fetching: wait for it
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
            self.editorApi()   # open editors get the new one
        self.wowapiChanged.emit()

    @Slot(result=str)
    def helperState(self):
        """The helper addon (helper.py) for Settings: {status: nowow|missing|current|outdated, buggrabber, folder,
        version, latest}. Also updates helperInfo."""
        try:
            st = helper.state(self.reg.wow_root, self.interface_)
        except OSError:
            st = {"status": "nowow", "buggrabber": False, "folder": ""}
        if st != self._helper:
            self._helper = st
            self.helperChanged.emit()
        return json.dumps(st, ensure_ascii=False)

    @Property(str, notify=helperChanged)
    def helperInfo(self):
        return json.dumps(self._helper, ensure_ascii=False)

    def _check_helper(self):
        """helper.state in a thread (the AddOns folder may be on a slow disk) → helperInfo."""
        wow, iface = self.reg.wow_root, self.interface_

        def work():
            try:
                st = helper.state(wow, iface)
            except OSError:
                return
            self._helperDone.emit(json.dumps(st, ensure_ascii=False))
        self._thread(work)

    def _on_helper(self, data):
        st = json.loads(data)
        if st != self._helper:
            self._helper = st
            self.helperChanged.emit()

    @Property(str, notify=wowapiChanged)
    def wowapiState(self):
        """{running, fetched (s, 0 = never), error} for Settings."""
        i = wowapi.info() or {}
        return json.dumps({"running": self._wowapi_running, "fetched": i.get("fetched", 0),
                           "error": self._wowapi_error}, ensure_ascii=False)

    @Slot()
    def wowapiRefresh(self):
        self._start_wowapi(force=True)

    # ── update of GoblinAddon itself (update.py) ──
    def start_update_checks(self):
        """From goblinaddon.py (not in a test shot): check shortly after start and then every third hour."""
        if update.frozen():   # what a finished swap left next to the program
            self._thread(lambda: selfupdate.cleanup())
        QTimer.singleShot(8000, self.checkUpdate)
        self._update_timer.start()

    @Slot(str)
    def reportProblem(self, current):
        """Report a problem: the template on GitHub in the browser, with version and system filled in."""
        QDesktopServices.openUrl(QUrl(update.report_url(current)))

    @Property(str, notify=updateChanged)
    def updateInfo(self):
        """JSON: update.check() + checking + version (the settings, the Update box)."""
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

    def _update_plan(self):
        """Source: git pull. Prebuilt: download + unpack next to the program (selfupdate.py), swap at the restart."""
        if self._update.get("kind") == "release":
            return selfupdate.plan(self._update, progress=lambda done, size: self._updateProgress.emit(done, size))
        return update.plan(self._update if self._update.get("kind") == "git" else None)

    @Slot(result=str)
    def updatePlan(self):
        """The plan: JSON {ok, text}. Changes nothing."""
        p = self._update_plan()
        return json.dumps({"ok": p.ok, "text": release.describe(p)}, ensure_ascii=False)

    @Slot()
    def applyUpdate(self):
        """Runs the plan (git pull --ff-only) in a thread → updateApplied {ok, log, pip}."""
        def work():
            p = self._update_plan()
            git = self._update.get("kind") == "git"
            rc, before, _ = update._git("rev-parse", "HEAD", timeout=10) if git else (1, "", "")
            try:
                log = release.execute(p, None)
                pip = git and rc == 0 and update.requirements_changed(before)
                self.updateApplied.emit(json.dumps({"ok": True, "log": log, "pip": pip,
                                                    "command": proc.pip_command("-r", os.path.join(update.HERE, "requirements.txt"))}))
            except Exception as e:  # noqa: BLE001 – StepError/RuntimeError/OSError: shown in the box
                self.updateApplied.emit(json.dumps({"ok": False, "log": str(e)}))
        self._thread(work)

    @Slot()
    def restartApp(self):
        """Restart after the update: the same program with the same arguments, then this one closes."""
        from PySide6.QtCore import QProcess  # noqa: PLC0415
        if update.frozen() and selfupdate.ready():   # prebuilt: the script swaps the folders once this one has quit
            if selfupdate.launch(selfupdate.write_script(selfupdate.install_root(), os.getpid())):
                QGuiApplication.quit()
                return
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
        """The editor wants the API extract → apiData (read in a thread the first time, then from memory)."""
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

    # ── the registry and status ──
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

    # ── the Lua errors from the game (bugs.py, BugSack) ──
    def _check_bugs(self, force=False):
        stamp = bugs.stamp(self.reg.wow_root)
        if stamp == self._bugs_stamp and not force:
            return
        self._bugs_stamp = stamp
        wow, addons, adir = self.reg.wow_root, list(self.reg.addons), self.reg.addons_dir

        def work():
            data = {}
            for key, fn in (("bugs", bugs.per_addon), ("logs", bugs.logs_per_addon),
                            ("others", lambda w, a: bugs.others(w, a, adir))):
                try:
                    data[key] = fn(wow, addons)
                except Exception:  # noqa: BLE001 – a broken file must not stop the window
                    data[key] = {}
            self._bugsDone.emit(json.dumps(data, ensure_ascii=False), stamp)
        self._thread(work)

    def _on_bugs(self, data, stamp):
        d = json.loads(data)
        new, logs, others = d.get("bugs") or {}, d.get("logs") or {}, d.get("others") or {}
        if new != self._bugs or logs != self._logs or others != self._others:
            changed = new != self._bugs
            self._bugs, self._logs, self._others = new, logs, others
            self.bugsChanged.emit()
            if changed:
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
            except Exception:  # noqa: BLE001 – a half-written file during the update: the next check takes it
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
            self._check_helper()       # a new Interface: the helper's toc is out of date
            if changed_patch:
                self.refresh(False)    # toc state per addon
                QTimer.singleShot(1000, self._start_wowapi)   # after the API check if it starts (same sources)
        self._lacking = lacking
        if os.environ.get("GOBLINADDON_SHOT"):   # test shot: only reads, no fetch or notification
            return
        res = apicheck.load()
        if apicheck.available() and (not res or res.get("interface") != interface):
            # new patch (or first time): fetch the API again only if there is an older check to compare with
            self._start_api_check(fetch=res is not None, notify=True)
        else:
            self._maybe_notify(res)

    # ── the API check (apicheck.py) and the AI report (patchreport.py), shown in the patch box ──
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
        """The notification with Qt (Windows, Mac, Linux without notify-send): an icon in the system tray that shows the message.
        Click on the message or the icon → the patch box; the icon then disappears (or after a while)."""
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
        QTimer.singleShot(10 * 60 * 1000, self._tray.hide)   # no click: gone after ten minutes
        return True

    def _tray_open(self):
        if getattr(self, "_tray", None) is not None:
            self._tray.hide()
        self._notifyOpen.emit("")

    def _on_notify_open(self, token):
        if token:   # Wayland: Qt uses it in requestActivate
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
        self._api_json = None   # the API check may have fetched the index anew: the editors get the new one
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
        """Addons the fix runs for: those affected according to the check and/or the report, otherwise all."""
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

    @Property(str, notify=bugsChanged)
    def otherBugs(self):
        """Errors in other people's addons: {folder: {info: {title, version, author, website}, errors: […]}}."""
        return json.dumps(self._others, ensure_ascii=False)

    @Slot(str, result=str)
    def otherReport(self, folder):
        """The text to send to the addon's developer."""
        g = self._others.get(folder)
        return bugs.report(g["info"], g["errors"], ".".join((self.version or "").split(".")[:3])) if g else ""

    @Slot(str)
    def otherDismiss(self, folder):
        """Hides the errors of another addon that exist now (new ones show again)."""
        g = self._others.get(folder)
        if g and g["errors"]:
            bugs.dismiss("other:" + folder, max(e["time"] for e in g["errors"]))
            self._check_bugs(force=True)

    @Property(str, notify=bugsChanged)
    def logs(self):
        return json.dumps(self._logs, ensure_ascii=False)

    @Slot(str)
    def logAsk(self, name):
        """Sends the debug log to the chosen AI in the addon's chat."""
        lines = self._logs.get(name)
        if lines and name not in self._runs:
            self.send(name, bugs.log_prompt(name, lines))

    @Slot(str)
    def logClear(self, name):
        """Hides the log lines that exist now (the game's file is not touched; new lines show again)."""
        lines = self._logs.get(name)
        if lines:
            bugs.dismiss(name, max(e["n"] for e in lines), bugs.LOG_SEEN)
            self._check_bugs(force=True)

    @Slot(str)
    def bugsAsk(self, name):
        """Sends the errors to the chosen AI in the addon's chat."""
        errs = self._bugs.get(name)
        if errs and name not in self._runs:
            self.send(name, bugs.prompt(name, errs))

    # ── the upload to CurseForge on GitHub (package.build_status) ──
    @Slot(str)
    def watchBuild(self, name):
        """After Release: follows the release workflow on GitHub until it is done (at most 20 minutes, in a thread)."""
        a = self._addon(name)
        if not a or not a.release or not a.repo:
            return

        def work():
            time.sleep(8)   # give GitHub time to start the run after the tag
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
        """The folder where the zip files end up (package.zip_dir)."""
        d = package.zip_dir()
        if os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    @Slot(str)
    def openUrl(self, url):
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))

    # ── add-on to someone else's addon (basedon.py) ──
    @Slot()
    def baseScan(self):
        """New addon → Builds on …: the installed addons in AddOns (folder name + title), in a thread."""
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
        """The original has been updated: the AI checks the add-on against the changes, then the new one becomes the checked one."""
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
        """The original's new version counts as checked (the copy is reread), without AI."""
        a = self._addon(name)
        if not a or not a.builds_on:
            return

        def work():
            basedon.snapshot(self.reg.addons_dir, a.builds_on)
            self._baseSeenDone.emit(name)
        self._thread(work)

    @Slot(str, bool)
    def setNoRelease(self, name, on):
        """The unreleased commits need no release (on) – or do again. Only state/norelease.json, never the repo."""
        d = self._status.get(name)
        if not d:
            return
        norelease.mark(name, d.get("sinceTag") or [], on)
        _no_release(d)
        if not on and d.get("sinceTag") and d.get("dot") == "ok":
            d["dot"] = "warn"
        self.statusChanged.emit()

    @Slot(str, result=str)
    def lintRows(self, name):
        """The lint warnings for the list (wowcheck.parse on the luacheck text in the status)."""
        st = self._status.get(name) or {}
        return json.dumps(wowcheck.parse(st.get("luacheckText") or ""), ensure_ascii=False)

    @Slot(str)
    def lintAsk(self, name):
        """Sends the lint warnings to the chosen AI in the addon's chat."""
        text = (self._status.get(name) or {}).get("luacheckText")
        if text and name not in self._runs:
            self.send(name, wowcheck.prompt(name, text))

    @Slot(str)
    def bugsDismiss(self, name):
        """Hides the errors that exist now (BugSack's file is not touched; new errors show again)."""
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
                try:   # the missing libraries; the upload on GitHub only when fetching (the network)
                    d["libsMissing"] = package.libs_missing(a) if not st.error else []
                    if fetch:
                        self._builds[a.name] = package.build_status(a)
                except Exception:  # noqa: BLE001
                    d["libsMissing"] = []
                d["build"] = self._builds.get(a.name)
                try:   # add-on to someone else's addon: has the original been updated since it was checked?
                    d["base"] = basedon.state(self.reg.addons_dir, a)
                except Exception:  # noqa: BLE001
                    d["base"] = None
                if d["libsMissing"]:
                    d["dot"] = "bad"
                _no_release(d)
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

    # ── the icons (toc IconTexture → state/icons/<addon>.png), in a thread ──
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
                except Exception:  # noqa: BLE001 – a broken image = monogram
                    p = ""
                if p:
                    out[a.name] = QUrl.fromLocalFile(p).toString()
            self._iconsDone.emit(json.dumps(out))
        self._thread(work)

    def _on_icons(self, data):
        self._icons.update(json.loads(data))
        self.iconsChanged.emit()

    # ── what Claude is doing right now, and when it was fetched ──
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

    # ── the chat with Claude (claude_run, one session per addon) ──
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

    # ── the AI choice (ai.py): provider, model, effort – applies to the next message ──
    @Property(str, notify=aiChanged)
    def aiChoice(self):
        d = ai.load()
        return json.dumps({**d, "label": ai.label(d), "providers": ai.providers(d)}, ensure_ascii=False)

    def _refresh_models(self, provs=tuple(ai.CATALOGS)):
        """ChatGPT's and Gemini's models from the CLIs (ai.refresh_models) – in a thread, the list updates when done."""
        done = self._modelsDone
        threading.Thread(target=lambda: done.emit(any([ai.refresh_models(p) for p in provs])), daemon=True).start()

    def _on_models(self, changed):
        if changed:
            self.aiChanged.emit()

    @Property(str, notify=aiChanged)
    def aiName(self):
        """The name of the chosen AI (the provider table in ai.py), for the texts in the window."""
        d = ai.load()
        return ai.PROVIDERS[d["provider"]]["name"]

    @Slot(str, str)
    def setAi(self, key, value):
        before = ai.load()["provider"]
        d = ai.save(key, value)
        if key == "provider" and d["provider"] != before:   # own session per provider: the chat starts over
            for name, rows in list(self._chats.items()):
                if rows and name not in self._runs:
                    self.chatAdd(name, "info", i18n.t("Now {ai} – a new chat starts.", ai=ai.PROVIDERS[d["provider"]]["name"]))
            self.workModeChanged.emit()
            if d["provider"] in ai.CATALOGS:
                self._refresh_models((d["provider"],))
        self.aiChanged.emit()

    # ── Settings: accent, style and the glass tint (look.py → state/settings.json) – applies at once ──
    @Property(str, notify=lookChanged)
    def lookChoice(self):
        return json.dumps(look.choice(), ensure_ascii=False)

    @Slot(str, str)
    def setLook(self, key, value):
        if look.set_choice(key, value):
            if self.look_check:
                self.look_check()
            self.lookChanged.emit()

    # ── the list on the left collapsed to an icon strip (saved in state/settings.json) ──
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
        if a and text.lower() in ("/clear", "/new") and name not in self._runs:
            self.clearChat(name)
        elif a and text and name not in self._runs:
            self.start_claude(a, text)

    @Slot(str)
    def clearChat(self, name):
        """/clear in the chat, for every AI and without a run: the next message starts a new conversation; what is
        above stays visible (New chat also moves it to History)."""
        claude_run.set_session(name, None)
        self._started.add(name)
        if self._usage.pop(name, None) is not None:
            usage.save(self._usage)
            self.usageChanged.emit()
        self.chatAdd(name, "tool", i18n.t("New conversation – {ai} no longer sees what is above.", ai=self.aiName))

    @Slot(str, str, str)
    def sendWithImages(self, name, text, paths):
        """The chat's message with pasted pictures (paste.py): their paths in the message, their folder readable."""
        a = self._addon(name)
        text = text.strip()
        imgs = [p for p in json.loads(paths or "[]") if os.path.isfile(p)]
        if not a or name in self._runs or not (text or imgs):
            return
        prompt = (text or "Look at the screenshot(s).") + paste.note(imgs)
        self.start_claude(a, prompt, show_prompt=paste.shown(text, imgs), images=imgs)

    def start_claude(self, a, prompt, extra_args=(), show_prompt=None, on_finished=None, images=()):
        if a.name not in self._started:
            # Every program start = new session (like /clear); the old chat becomes only history.
            self._started.add(a.name)
            claude_run.set_session(a.name, None)
        self.chatAdd(a.name, "you", show_prompt or prompt)
        n = a.name
        if not claude_run.get_session(n) and self._usage.pop(n, None) is not None:   # a new chat counts from 0
            self.usageChanged.emit()
        add_dirs = [paste.DIR] if images else []
        if a.builds_on:   # add-on: the copy of the original's code to read (basedon.py), never the original itself
            ref = basedon.ref_dir(a.builds_on)
            if os.path.isdir(ref):
                add_dirs.append(ref)
                if not claude_run.get_session(n):   # new session: where the original is and the rules
                    prompt = basedon.note(a) + prompt
        run = claude_run.Run(
            prompt, a.workdir, session=claude_run.get_session(n), add_dirs=add_dirs,
            on_text=lambda t: self._chatAdd.emit(n, "claude", t),
            on_tool=lambda t: self._chatAdd.emit(n, "tool", t),
            on_done=lambda r, res, err: self._runDone.emit(n, r, res, err or ""),
            on_usage=lambda r: self._usageLive.emit(n, r.usage["context"] or 0),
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
        self._count_usage(name, run)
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

    def _on_usage_live(self, name, ctx):
        if ctx and name in self._runs:
            self._live[name] = ctx
            self.usageChanged.emit()

    def _count_usage(self, name, run):
        self._live.pop(name, None)
        u = getattr(run, "usage", None)
        if not u:
            return
        if u["input"] or u["output"] or u["context"]:
            self._usage[name] = usage.add(self._usage.get(name), u, run.provider)
        if u["limits"]:
            self._usage.setdefault("_limits", {})[run.provider] = {"limits": u["limits"], "at": int(time.time())}
        if u["window"]:   # the size, for the meter during the next chat's first run
            self._usage.setdefault("_window", {})[run.provider] = u["window"]
        try:
            usage.save(self._usage)
        except OSError:
            pass
        self.usageChanged.emit()

    # ── Settings: the AI's skills (aiskills.py) and when New chat lights up ──
    @Property(int, notify=skillsChanged)
    def newChatAt(self):
        """The context % at which New chat is highlighted (setup.json newchat_at, 50–90, default 70)."""
        v = (setup.load() or {}).get("newchat_at", 70)
        return v if isinstance(v, int) and 50 <= v <= 90 else 70

    @Slot(int)
    def setNewChatAt(self, pct):
        setup.save(newchat_at=max(50, min(90, int(pct))))
        self.skillsChanged.emit()

    @Slot(result=str)
    def skillsState(self):
        return json.dumps(aiskills.listing(), ensure_ascii=False)

    @Slot(bool)
    def setSkillsBuiltin(self, on):
        setup.save(skills_builtin=bool(on))
        self.skillsChanged.emit()

    @Slot(str, result=str)
    def newSkill(self, name):
        """A new skill of the user's from the template, opened with the system's program: "" or the error."""
        try:
            path = aiskills.new_skill(name)
        except OSError as e:
            return str(e)
        if not path:
            return i18n.t("You already have a skill with that name.")
        self.skillsChanged.emit()
        err = editor.open_path(path)
        return "" if err in ("", "none") else err

    @Slot()
    def openSkillsFolder(self):
        os.makedirs(aiskills.OWN, exist_ok=True)
        editor.open_path(aiskills.OWN)

    @Slot(str, result=str)
    def chatUsage(self, name):
        """The chat's tokens and context + the chosen AI's quota: {chat: {input, output, context, window, provider},
        limits: [{window, used, resets}], at}."""
        prov = ai.load()["provider"]
        chat = self._usage.get(name) or {} if name in self._started else {}   # the first message starts a new chat
        if chat.get("provider") not in (None, prov):
            chat = {}
        if self._live.get(name):   # during a run: the context now, the size from the last run
            chat = dict(chat, context=self._live[name],
                        window=chat.get("window") or (self._usage.get("_window") or {}).get(prov))
        lim = (self._usage.get("_limits") or {}).get(prov) or {}
        return json.dumps({"chat": chat, "limits": lim.get("limits") or [], "at": lim.get("at")})

    @Slot(str)
    def newChat(self, name):
        if name in self._runs:
            return
        if self._usage.pop(name, None) is not None:
            usage.save(self._usage)
            self.usageChanged.emit()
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

    # ── the popups: plans (computed → shown → run exactly so), everything in threads ──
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
        """kind = push | pull | release | newaddon | removeaddon | helper | helperremove | rollback | dropunreleased | curseforge | tocadd | tocremove | newfile | replace | rename. Answer via planReady(token, json)."""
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
                elif kind == "pull":   # fetches first, so that what is shown is what GitHub has now
                    plan, a = pull.plan(addon), addon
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
                elif kind == "rename":   # F2 in the editor
                    plan = luarefs.rename_plan(addon, p.get("file", ""), int(p.get("line") or 1), int(p.get("col") or 1),
                                               p.get("to", ""))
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
                elif kind == "curseforge":   # the token never passes through the program (the user adds it on GitHub)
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
                elif kind == "helper":   # the helper addon in AddOns (helper.py): install/update
                    plan, a = helper.install_plan(self.reg.wow_root, self.interface_)
                elif kind == "helperremove":
                    plan, a = helper.remove_plan(self.reg.wow_root)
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
            except Exception as e:  # noqa: BLE001 – show the error instead of crashing the window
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
        """From QML when planDone has come: the chat line, new status, new addon into the list."""
        d = json.loads(data)
        if d.get("reload"):   # Fetch from GitHub: many new addons – reread the registry
            self._reload()
            return
        name = d["name"]
        if name == helper.Target.name:   # the helper was installed, updated or removed
            self._check_helper()
            return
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
        """The dialog Add to toc: which toc files, the line written and the file lines (to choose a place among)."""
        a = self._addon(name)
        return json.dumps(tocedit.add_info(a, tocedit.clean_rel(rel)) if a else {"tocs": [], "error": "no addon"},
                          ensure_ascii=False)

    @Slot(str, result=str)
    def curseforgeInfo(self, name):
        """The CurseForge guide: the repo's page on GitHub for a new secret, and the secret's name."""
        a = self._addon(name)
        repo = a.repo if a else ""
        return json.dumps({"repo": repo, "secret": curseforge.SECRET,
                           "url": curseforge.secret_url(repo) if repo else ""}, ensure_ascii=False)

    @Slot(str, result=str)
    def pushInfo(self, name):
        a = self._addon(name)
        tracked, untracked = gitinfo.dirty(a)
        if not a.repo:   # only on the computer: "Save version" of everything that changed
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
        st = self._status.get(name, {})
        changed = bool(st.get("sinceTag") or st.get("tracked"))
        if release.waiting_version(a):   # already bumped but never tagged (e.g. by the AI in the chat): release that one
            info["bump"] = {"current": old, **info["bump"]}
        if "current" in info["bump"] and a.changelogs and all(release.has_entry(a, c, old) for c in a.changelogs):
            info["note"] = i18n.t("The text for {version} is already in the changelog.", version=old)
        elif a.changelogs:
            first = a.changelogs[0]
            items = []
            if first["style"] == "txt-underline-unreleased":
                items = changelog.unreleased(toc.read(a.path(first["file"])))
            if items:
                info["draft"] = changelog.format_draft(items)
                info["note"] = i18n.t("The text is taken from Unreleased.")
            else:
                info["suggest"] = changed
        else:   # no changelog file: the text goes into the release commit (release_plan), same AI draft
            info["suggest"] = changed
        if os.environ.get("GOBLINADDON_SHOT"):   # test shot: runs nothing (no AI draft)
            info["suggest"] = False
        return json.dumps(info, ensure_ascii=False)

    @Slot(str)
    def suggestChangelog(self, name):
        a = self._addon(name)

        def work():
            try:
                tag = gitinfo.last_tag(a)
                commits = gitinfo.commit_bodies_since(a, tag)
                diff = gitinfo.diff_since(a, tag, [c["file"] for c in a.changelogs])
                example = ""
                if a.changelogs:
                    cl = a.changelogs[0]
                    example = changelog.latest_entry_example(cl["style"], toc.read(a.path(cl["file"])))
                style = (f"Same tone and language as the previous entry below. "
                         if example else "Same language as the commits. ")
                prompt = (
                    f"Write the changelog entries for the next version of the WoW addon {a.name}, from the commits "
                    f"and the code changes since {tag or 'the start'}. Write for players: what is noticeable in the game, no internal "
                    f"details, no Co-Authored-By. {style}Merge what "
                    "belongs together; at most 6 entries.\n\nAnswer ONLY with the lines, one per entry, in the form\n"
                    "fixed: <text>\nadded: <text>\nchanged: <text>\n\n"
                    + (f"Previous entry (style sample):\n{example}\n\n" if example else "")
                    + f"The commits:\n{commits[:12000]}\n"
                    + (f"\nThe code changes (also those not committed yet; the commit messages may leave things out):\n{diff}" if diff else "")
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
    def readChanges(self, name):
        """The Changes panel beside the chat (livechanges.files) → changesReady. One reading at a time per addon; asked
        for again meanwhile = one more afterwards, so the last answer is never older than the last question."""
        a = self._addon(name)
        if not a:
            return
        if name in self._changes:
            self._changes[name] = True
            return
        self._changes[name] = False

        def work():
            try:
                d = livechanges.files(a)
            except Exception as e:  # noqa: BLE001
                d = {"error": str(e)[:300]}
            self._changesDone.emit(name, json.dumps(d, ensure_ascii=False))
        self._thread(work)

    def _on_changes(self, name, data):
        again = self._changes.pop(name, False)
        self.changesReady.emit(name, data)
        if again:
            self.readChanges(name)

    @Slot(str)
    def fileList(self, name):
        """The Files tab: what the toc files load, missing and unloaded files (tocfiles.files) → filesReady."""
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
        """The read view: the file's text (+ latest commit if it is changed) → fileReady."""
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
        """Opens the file in the chosen editor (only starts it). "" = ok, otherwise the error."""
        a = self._addon(name)
        return editor.open_file(a, rel, line) if a else "no addon"

    @Slot(str, str, str, str, str, bool)
    def saveFile(self, name, rel, text, base_hash, encoding, force):
        """The editor: saves what the user wrote (editor.save, in a thread) → fileSaved; then the state is reread."""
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
        """The editor: the errors on the lines – luacheck on the text as it stands (in a thread) + calls to API that does not exist
        (apicalls) + the Lua errors from the game → problemsReady; then the addon's own functions → symbolsReady.
        version = the text's version in the editor (answers to an older text are dropped there)."""
        a = self._addon(name)
        if not a:
            return
        errs = list(self._bugs.get(name, []))
        adir = self.reg.addons_dir

        def work():
            try:
                calls = apicalls.check(a, rel, text, adir)
                at = {(p["line"], p["col"]) for p in calls}   # same name: the API line says more than luacheck W113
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
                    # same as last time (typing inside a function): not sent again (big addon ≈ 200 kB)
                    # – but another file in the editor or a new page needs them: the key is (addon, file)
                    if self._last_syms.get((name, rel)) != out:
                        self._last_syms = {(name, rel): out}
                        self.symbolsReady.emit(name, rel, out)
        self._thread(work)

    @Slot(str, str, str, result=int)
    def searchFiles(self, name, query, opts):
        """Search all the addon's files (in a thread) → searchReady(addon, number, json). opts = json {case, regex, word}.
        Answers to an older search are dropped in QML (the number)."""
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

    @Slot(str, str, str, int, int, result=int)
    def findUses(self, name, rel, text, line, col):
        """Where the name at line/col is used (luarefs.uses, in a thread) → usesReady(addon, number, json). text = the file as it
        stands in the editor. Shares the number with searchFiles: a new search drops the older answer."""
        self._search_seq += 1
        seq = self._search_seq
        a = self._addon(name)

        def work():
            try:
                d = luarefs.uses(a, rel, text, line, col) if a else {"error": "no addon"}
            except Exception as e:  # noqa: BLE001
                d = {"error": str(e)[:300]}
            if seq == self._search_seq:
                self.usesReady.emit(name, seq, json.dumps({"files": [], "maybe": [], "total": 0, "maybeTotal": 0, "name": "", **d},
                                                          ensure_ascii=False))
        self._thread(work)
        return seq

    @Slot(str, str, str, result=int)
    def quickItems(self, name, rel, text):
        """Go to file/function (QuickOpen.qml): the addon's files and functions (quickopen.items, in a thread) → quickReady.
        rel/text = the file in the editor as it stands ("" = none)."""
        self._quick_seq += 1
        seq = self._quick_seq
        a = self._addon(name)

        def work():
            try:
                d = quickopen.items(a, rel, text) if a else {"files": [], "symbols": []}
            except Exception:  # noqa: BLE001
                d = {"files": [], "symbols": []}
            self.quickReady.emit(name, seq, json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        self._thread(work)
        return seq

    @Slot(str, str, str, result=str)
    def editorAsk(self, name, rel, data):
        """The editor (right-click): explain / fix / ask about the lines → the addon's chat. data = json {kind, from, to,
        code, problems, question}. "" = sent, "running" = the AI is already working, otherwise the error."""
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
        """To the clipboard (the right-click: Copy path)."""
        QGuiApplication.clipboard().setText(text)

    @Slot(str, str)
    def showInFolder(self, name, rel):
        """The file manager with the file selected (or the folder); in a thread – gdbus can be slow. Error → fileShown."""
        a = self._addon(name)
        if not a:
            return
        self._thread(lambda: self.fileShown.emit(name, editor.show_in_folder(a, rel)))

    @Property(str, notify=workModeChanged)
    def workMode(self):
        """"ai" = Create with AI (chat first), "code" = Code yourself (editor first). One choice for the whole window."""
        return "code" if (setup.load() or {}).get("mode") == "code" else "ai"

    @Property(bool, notify=workModeChanged)
    def aiConnected(self):
        """AI to use: in Code yourself the user's choice With/Without AI (ai.connected). Create with AI has no such
        button, so the choice does not apply there (it hid the changelog draft in Release without a word)."""
        return ai.connected() if self.workMode == "code" else ai.installed()

    @Slot(bool)
    def setAiConnected(self, on):
        ai.set_connected(on)
        self.workModeChanged.emit()

    @Property(bool, notify=workModeChanged)
    def sideChatOpen(self):
        """Code yourself with AI: the chat beside the editor expanded (setup.json "sidechat", default yes)."""
        return (setup.load() or {}).get("sidechat", True) is not False

    @Slot(bool)
    def setSideChatOpen(self, on):
        setup.save(sidechat=bool(on))
        self.workModeChanged.emit()

    @Property(bool, notify=workModeChanged)
    def changesOpen(self):
        """Create with AI: the Changes panel beside the chat expanded (setup.json "changes", default no)."""
        return (setup.load() or {}).get("changes", False) is True

    @Slot(bool)
    def setChangesOpen(self, on):
        setup.save(changes=bool(on))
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
        """Settings: lupa missing (from source) → the command that installs it. JSON {} or {command, fallback}.
        constant: lupa can only arrive through a restart of the program."""
        return json.dumps(proc.lupa_hint(), ensure_ascii=False)

    @Slot(str)
    def setEditor(self, editor_id):
        if editor.choose(editor_id):
            self.editorChanged.emit()

    @Slot(str, result=str)
    def addEditor(self, url):
        """Settings → Add your own …: the program the user picked (file URL or path). JSON {ok, id, name, error}."""
        r = editor.add_custom(self.localPath(url))
        if r["ok"]:
            self.editorChanged.emit()
        return json.dumps(r, ensure_ascii=False)

    @Slot(str)
    def removeEditor(self, editor_id):
        editor.remove_custom(editor_id)
        self.editorChanged.emit()

    # ── the patch update: toc in all (script) + Claude check per addon, no tag ──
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
