-- GoblinAddon Helper, two things for GoblinAddon (WoW writes the file on /reload and logout; GoblinAddon reads it then):
-- 1. The game's Lua errors (and Lua warnings) when BugSack/BugGrabber is not installed: GoblinAddonHelperDB.errors in the same form as
--    BugGrabberDB.errors (message, stack, locals, time, session, counter), and a short line in the chat. Blizzard's
--    own error display is left as it is.
-- 2. A debug log for your own addons: GoblinAddon_Log(...) – like print, but saved, and shown in GoblinAddon on the
--    addon that wrote it. Guard the calls, the helper is optional: if GoblinAddon_Log then GoblinAddon_Log("x", x) end
--    /galog shows the latest log lines in the chat; /galog errors opens the error window, /galog errors clear
--    empties the error list (also the Clear button). The minimap button does the same and shows the number of errors.
-- Installed and updated by GoblinAddon (Settings) – changes here are overwritten. The {…} are filled in then.
local ADDON = ...
local CATCH = not BugGrabber    -- BugGrabber catches the errors and GoblinAddon reads its file instead

local MAX_ERRORS = 100          -- the newest are kept
local MAX_LOG = 1000            -- log lines, the newest are kept
local MAX_TEXT = 1000           -- characters in one log line
local CHAT_EVERY = 5            -- seconds between two chat lines at most (more errors are counted together)
-- The texts are filled in by GoblinAddon in the chosen language; English if one was left unfilled.
local function T(text, english)
    return text:find("^{[A-Z_]+}$") and english or text
end
local L_ONE = T("{ONE}", "new Lua error in %s – /galog errors shows it (GoblinAddon after /reload).")
local L_MANY = T("{MANY}", "%d new Lua errors – /galog errors shows them (GoblinAddon after /reload).")
local PREFIX = "|cff4cb782GoblinAddon:|r "

local issecret = issecretvalue or function() return false end
local db, session
local pending = {}              -- errors before the saved variables are loaded (without LoadSavedVariablesFirst)
local pendingLog = {}           -- the same for log lines

local function setup()
    if db then return end
    GoblinAddonHelperDB = type(GoblinAddonHelperDB) == "table" and GoblinAddonHelperDB or {}
    db = GoblinAddonHelperDB
    if type(db.errors) ~= "table" then db.errors = {} end
    if type(db.log) ~= "table" then db.log = {} end
    db.logSeq = tonumber(db.logSeq) or 0
    db.session = (tonumber(db.session) or 0) + 1
    session = db.session
end

-- ── the chat line: at most one per CHAT_EVERY seconds ──
local unshown, unshownFolder, lastLine, timerOn = 0, nil, -CHAT_EVERY, false

local function say()
    timerOn = false
    if unshown == 0 then return end
    if unshown == 1 then
        print(PREFIX .. L_ONE:format(unshownFolder or "?"))
    else
        print(PREFIX .. L_MANY:format(unshown))
    end
    unshown, unshownFolder, lastLine = 0, nil, GetTime()
end

local popup   -- the error window (further down)
local updateButton = function() end   -- the minimap button (further down)

local function announce(msg)
    updateButton()
    if popup then   -- the window must never break the error handler: a failure is said in the chat instead
        local ok, err = pcall(popup)
        if not ok then print(PREFIX .. "error window: " .. tostring(err)) end
    end
    unshown = unshown + 1
    unshownFolder = msg:match("AddOns[/\\]([^/\\]+)[/\\]") or msg:match("AddOn '([^']+)'") or unshownFolder
    if timerOn then return end
    local wait = lastLine + CHAT_EVERY - GetTime()
    if wait <= 0 or not C_Timer then
        say()
    else
        timerOn = true
        C_Timer.After(wait, say)
    end
end

-- ── saving an error ──
local busy = false

local function store(msg, stack, locals)
    if busy then return end     -- an error while saving an error
    busy = true
    if issecret(msg) then
        msg = "(the error text is a secret value)"
    end
    msg = tostring(msg or "")
    if issecret(stack) then stack = "debugstack() returned secrets." end
    if issecret(locals) then locals = "debuglocals() returned secrets." end
    if not db then
        if #pending < MAX_ERRORS then pending[#pending + 1] = { msg, stack, locals } end
        busy = false
        return
    end
    local errs, now = db.errors, time()
    for i = #errs, 1, -1 do     -- the same error again: count it, newest last
        local e = errs[i]
        if e.message == msg then
            e.counter = (tonumber(e.counter) or 1) + 1
            e.time = now
            local fresh = e.session ~= session
            if fresh then
                e.session, e.stack, e.locals = session, stack, locals
            end
            table.remove(errs, i)
            errs[#errs + 1] = e
            busy = false
            if fresh then announce(msg) end
            return
        end
    end
    errs[#errs + 1] = { message = msg, stack = stack, locals = locals, time = now, session = session, counter = 1 }
    while #errs > MAX_ERRORS do table.remove(errs, 1) end
    busy = false
    announce(msg)
end

-- ── the debug log ──
local function show(v, depth)
    if issecret(v) then return "<secret>" end
    if type(v) ~= "table" then return tostring(v) end
    if depth > 1 then return "{…}" end
    local parts, n = {}, 0
    for k, val in pairs(v) do
        n = n + 1
        if n > 20 then parts[#parts + 1] = "…" break end
        parts[#parts + 1] = (issecret(k) and "<secret>" or tostring(k)) .. "=" .. show(val, depth + 1)
    end
    return "{" .. table.concat(parts, ", ") .. "}"
end

local function addLine(e)
    local log = db.log
    db.logSeq = db.logSeq + 1
    e.n, e.session = db.logSeq, session
    log[#log + 1] = e
    if #log > MAX_LOG + 100 then           -- trim in one go, not one line per call
        local keep = {}
        for i = #log - MAX_LOG + 1, #log do keep[#keep + 1] = log[i] end
        db.log = keep
    end
end

function GoblinAddon_Log(...)
    local parts = {}
    for i = 1, select("#", ...) do parts[i] = show((select(i, ...)), 0) end
    local text = table.concat(parts, " ")
    if #text > MAX_TEXT then text = text:sub(1, MAX_TEXT) .. "…" end
    local folder, file, line
    local stack = debugstack(2, 3, 0)      -- the caller (the first line outside this file)
    if type(stack) == "string" and not issecret(stack) then
        for f, fi, l in stack:gmatch("AddOns[/\\]([^/\\]+)[/\\]([^:\"%]\n]+)[\"%]]*:(%d+)") do
            if f ~= ADDON then
                folder, file, line = f, fi, l
                break
            end
        end
    end
    local e = { time = time(), addon = folder or "?", file = file, line = tonumber(line), text = text }
    if db then addLine(e) elseif #pendingLog < MAX_LOG then pendingLog[#pendingLog + 1] = e end
end

-- ── the error window: GoblinAddon helper's own version of Blizzard's Lua error window ──
-- Created at load (hidden) with global names, so skin addons find it when they load:
-- GoblinAddonHelperErrorFrame + …Title, …Counter, …ScrollFrame, …EditBox, …PrevButton, …NextButton,
-- …SelectButton, …ClearButton, …ReloadButton, …ReloadText, …Hint, …CloseButton. The text is in an EditBox: select it and copy
-- with Ctrl+C. It opens by itself on a new error (after combat), and on /galog errors. While the helper catches the
-- errors it replaces Blizzard's error window (hidden when shown).
local NAME = "GoblinAddonHelperErrorFrame"
local hasTemplate = function(t)
    return C_XMLUtil and C_XMLUtil.GetTemplateInfo and C_XMLUtil.GetTemplateInfo(t) ~= nil
end
local BUTTON = hasTemplate("SharedButtonTemplate") and "SharedButtonTemplate" or "UIPanelButtonTemplate"
local SCROLL = hasTemplate("ScrollFrameTemplate") and "ScrollFrameTemplate" or "UIPanelScrollFrameTemplate"

local win = CreateFrame("Frame", NAME, UIParent, "BackdropTemplate")
win:SetSize(620, 400)
win:SetPoint("CENTER")
win:SetFrameStrata("DIALOG")
win:SetToplevel(true)
win:SetClampedToScreen(true)
win:SetMovable(true)
win:EnableMouse(true)
win:RegisterForDrag("LeftButton")
win:SetScript("OnDragStart", win.StartMoving)
win:SetScript("OnDragStop", win.StopMovingOrSizing)
win:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
win:SetBackdropColor(0.06, 0.08, 0.11, 0.96)
win:SetBackdropBorderColor(0.2, 0.24, 0.3, 1)
win:Hide()
tinsert(UISpecialFrames, NAME)   -- Escape closes it

win.Title = win:CreateFontString(NAME .. "Title", "ARTWORK", "GameFontNormal")
win.Title:SetPoint("TOPLEFT", 14, -12)
win.Title:SetText(T("{ERRORS_TITLE}", "Lua errors"))
win.Counter = win:CreateFontString(NAME .. "Counter", "ARTWORK", "GameFontHighlightSmall")
win.Counter:SetPoint("LEFT", win.Title, "RIGHT", 10, 0)

win.CloseButton = CreateFrame("Button", NAME .. "CloseButton", win, "UIPanelCloseButton")
win.CloseButton:SetPoint("TOPRIGHT", -2, -2)

win.ScrollFrame = CreateFrame("ScrollFrame", NAME .. "ScrollFrame", win, SCROLL)
win.ScrollFrame:SetPoint("TOPLEFT", 14, -38)
win.ScrollFrame:SetPoint("BOTTOMRIGHT", -32, 66)

win.EditBox = CreateFrame("EditBox", NAME .. "EditBox", win.ScrollFrame)
win.EditBox:SetMultiLine(true)
win.EditBox:SetAutoFocus(false)
win.EditBox:SetFontObject(ChatFontNormal)
win.EditBox:SetWidth(560)
win.ScrollFrame:SetScrollChild(win.EditBox)
win.ScrollFrame:SetScript("OnSizeChanged", function(_, w) win.EditBox:SetWidth(w) end)
win.EditBox:SetScript("OnEscapePressed", function() win:Hide() end)
win.EditBox:SetScript("OnTextChanged", function(eb, userInput)   -- read only: typing puts the text back
    if userInput and eb:GetText() ~= win.text then eb:SetText(win.text or "") end
end)

local function button(key, text, width)
    local b = CreateFrame("Button", NAME .. key, win, BUTTON)
    b:SetSize(width, 24)
    b:SetText(text)
    win[key] = b
    return b
end
button("PrevButton", T("{ERRORS_PREV}", "Previous"), 90):SetPoint("BOTTOMLEFT", 14, 12)
button("NextButton", T("{ERRORS_NEXT}", "Next"), 90):SetPoint("LEFT", win.PrevButton, "RIGHT", 6, 0)
button("ClearButton", T("{ERRORS_CLEAR}", "Clear"), 90):SetPoint("LEFT", win.NextButton, "RIGHT", 14, 0)
button("ReloadButton", T("{ERRORS_RELOAD}", "Reload"), 90):SetPoint("BOTTOMRIGHT", -14, 12)
button("SelectButton", T("{ERRORS_SELECT}", "Select all"), 130):SetPoint("RIGHT", win.ReloadButton, "LEFT", -6, 0)
win.Hint = win:CreateFontString(NAME .. "Hint", "ARTWORK", "GameFontDisableSmall")
win.Hint:SetPoint("RIGHT", win.SelectButton, "LEFT", -10, 0)
win.Hint:SetText("Ctrl+C")
win.ReloadText = win:CreateFontString(NAME .. "ReloadText", "ARTWORK", "GameFontHighlightSmall")
win.ReloadText:SetPoint("BOTTOMRIGHT", win.ReloadButton, "TOPRIGHT", 0, 8)
win.ReloadText:SetText(T("{ERRORS_RELOAD_TEXT}", "Reload to send it to GoblinAddon"))

local function errorText(e)
    local parts = {
        ("%s  ×%d  (session %s)"):format(date("%Y-%m-%d %H:%M:%S", e.time or 0), e.counter or 1, tostring(e.session or "?")),
        "", tostring(e.message or ""),
    }
    if e.stack and e.stack ~= "" then parts[#parts + 1] = "\nStack:\n" .. tostring(e.stack) end
    if e.locals and e.locals ~= "" then parts[#parts + 1] = "\nLocals:\n" .. tostring(e.locals) end
    return (table.concat(parts, "\n"):gsub("|", "||"))   -- shown and copied as written, no colour codes
end

local function showError(i)
    local errs = db and db.errors or {}
    local n = #errs
    win.index = math.max(1, math.min(i or n, n))
    local e = errs[win.index]
    win.text = e and errorText(e) or T("{ERRORS_EMPTY}", "No Lua errors saved.")
    win.Counter:SetText(n > 0 and (win.index .. " / " .. n) or "")
    win.EditBox:SetText(win.text)
    win.EditBox:SetCursorPosition(0)
    win.ScrollFrame:SetVerticalScroll(0)
    win.PrevButton:SetEnabled(win.index > 1)
    win.NextButton:SetEnabled(win.index < n)
    win.ClearButton:SetEnabled(n > 0)
    win:Show()
    if CATCH and ScriptErrorsFrame and ScriptErrorsFrame:IsShown() then ScriptErrorsFrame:Hide() end   -- ours replaces it
end

-- empties the list (also for GoblinAddon: it reads the same list after /reload)
local function clearErrors()
    if db then db.errors = {} end
    pending = {}
    updateButton()
    print(PREFIX .. T("{ERRORS_CLEARED}", "The error list is empty."))
end

win.ClearButton:SetScript("OnClick", function()
    clearErrors()
    showError()
end)
win.PrevButton:SetScript("OnClick", function() showError(win.index - 1) end)
win.NextButton:SetScript("OnClick", function() showError(win.index + 1) end)
win.ReloadButton:SetScript("OnClick", function()
    if C_UI and C_UI.Reload then C_UI.Reload() else ReloadUI() end
end)
win.SelectButton:SetScript("OnClick", function()
    win.EditBox:SetFocus()
    win.EditBox:HighlightText()
end)

local function showErrors()
    if not CATCH then
        print(PREFIX .. T("{ERRORS_BUGSACK}", "BugSack catches the errors – open it with /bugsack."))
        return
    end
    showError()   -- the newest
end

local toggleButton   -- the minimap button (further down)

SLASH_GOBLINADDONLOG1 = "/galog"
SlashCmdList.GOBLINADDONLOG = function(arg)
    if (arg or ""):lower():match("^%s*errors?%s+clear") then
        if CATCH then clearErrors() else print(PREFIX .. T("{ERRORS_BUGSACK}", "BugSack catches the errors – open it with /bugsack.")) end
        if win:IsShown() then showError() end
        return
    end
    if (arg or ""):lower():match("^%s*errors?") then
        local ok, err = pcall(showErrors)
        if not ok then print(PREFIX .. "error window: " .. tostring(err)) end
        return
    end
    if (arg or ""):lower():match("^%s*minimap") then
        toggleButton()
        return
    end
    local log = db and db.log or pendingLog
    if #log == 0 then
        print(PREFIX .. T("{LOG_EMPTY}", "The log is empty. Your addons write to it with GoblinAddon_Log(...)."))
        return
    end
    for i = math.max(1, #log - 9), #log do
        local e = log[i]
        print(("%s|cff8b98ad%s %s|r %s"):format(PREFIX, date("%H:%M:%S", e.time), e.addon, e.text))
    end
end

-- ── the minimap button, and the entry in the game's addon menu (AddonCompartmentFunc in the .toc) ──
-- GoblinAddon's logo: the puzzle piece is green without errors, red (and the number) with errors from this session.
-- Click: the error window, right-click: the latest log lines, drag: move it. /galog minimap hides and shows it.
-- Not with BugSack, which has its own button.
local ICON = "Interface\\AddOns\\" .. ADDON .. "\\icon.tga"
local ICON_ERROR = "Interface\\AddOns\\" .. ADDON .. "\\icon-error.tga"
local CIRCLE = "Interface\\CHARACTERFRAME\\TempPortraitAlphaMask"
local mini
if CATCH and Minimap then
    mini = CreateFrame("Button", "GoblinAddonHelperMinimapButton", Minimap)
    mini:SetSize(30, 30)
    mini:SetFrameStrata("MEDIUM")
    mini:SetFrameLevel(8)
    mini:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    mini:RegisterForDrag("LeftButton")
    mini.Icon = mini:CreateTexture(nil, "ARTWORK")
    mini.Icon:SetAllPoints()
    mini.Icon:SetTexture(ICON)
    local glow = mini:CreateTexture(nil, "HIGHLIGHT")
    glow:SetAllPoints()
    glow:SetTexture(CIRCLE)
    glow:SetVertexColor(1, 1, 1, 0.15)
    mini.Badge = mini:CreateTexture(nil, "OVERLAY", nil, 1)
    mini.Badge:SetSize(16, 16)
    mini.Badge:SetPoint("TOPRIGHT", 4, 4)
    mini.Badge:SetTexture(CIRCLE)
    mini.Badge:SetVertexColor(0.8, 0.1, 0.1, 1)
    mini.Count = mini:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    mini.Count:SetDrawLayer("OVERLAY", 2)
    mini.Count:SetPoint("CENTER", mini.Badge, "CENTER", 0, 0)
end

-- the errors from this session, and the newest of them
local function sessionErrors()
    local n, newest = 0, nil
    for _, e in ipairs(db and db.errors or {}) do
        if e.session == session then n, newest = n + 1, e end
    end
    return n, newest
end

local function placeButton()
    local saved = db and type(db.minimap) == "table" and db.minimap or {}
    local angle = math.rad(tonumber(saved.angle) or 200)
    local x, y = math.cos(angle), math.sin(angle)
    local w, h = Minimap:GetWidth() / 2 + 5, Minimap:GetHeight() / 2 + 5
    if GetMinimapShape and GetMinimapShape() == "SQUARE" then   -- out to the edge of the square
        local far = math.max(math.abs(x), math.abs(y))
        x, y = x / far, y / far
    end
    mini:ClearAllPoints()
    mini:SetPoint("CENTER", Minimap, "CENTER", x * w, y * h)
    mini:SetShown(not saved.hide)
end

local function refreshButton()
    if not mini then return end
    local n = sessionErrors()
    mini.Icon:SetTexture(n > 0 and ICON_ERROR or ICON)
    mini.Badge:SetShown(n > 0)
    mini.Count:SetText(n > 99 and "99+" or n > 0 and n or "")
end
updateButton = function() pcall(refreshButton) end   -- called while an error is saved: must never cause another
updateButton()

local function buttonClick(mouseButton)
    if mouseButton == "RightButton" then
        SlashCmdList.GOBLINADDONLOG("")
    elseif win:IsShown() then
        win:Hide()
    else
        SlashCmdList.GOBLINADDONLOG("errors")
    end
end

local function buttonTooltip(owner)
    local n, newest = sessionErrors()
    GameTooltip:SetOwner(owner, "ANCHOR_LEFT")
    GameTooltip:SetText("GoblinAddon")
    if n > 0 then
        GameTooltip:AddLine(T("{MINI_ERRORS}", "Lua errors this session: %d"):format(n), 1, 0.35, 0.35)
        local msg = tostring(newest.message)
        if #msg > 200 then msg = msg:sub(1, 200) .. "…" end
        GameTooltip:AddLine((msg:gsub("|", "||")), 0.8, 0.8, 0.8, true)
    elseif CATCH then
        GameTooltip:AddLine(T("{MINI_NONE}", "No Lua errors this session."), 0.5, 0.8, 0.5)
    end
    GameTooltip:AddLine(T("{MINI_CLICK}", "Click: the error window"), 1, 1, 1)
    GameTooltip:AddLine(T("{MINI_RIGHT}", "Right-click: the latest log lines in the chat"), 1, 1, 1)
    GameTooltip:Show()
end

toggleButton = function()
    if not mini then
        print(PREFIX .. T("{ERRORS_BUGSACK}", "BugSack catches the errors – open it with /bugsack."))
        return
    end
    if not db then return end
    if type(db.minimap) ~= "table" then db.minimap = {} end
    db.minimap.hide = not db.minimap.hide or nil
    placeButton()
    print(PREFIX .. (db.minimap.hide and T("{MINI_HIDDEN}", "The minimap button is hidden – /galog minimap shows it again.")
        or T("{MINI_SHOWN}", "The minimap button is shown.")))
end

if mini then
    mini:SetScript("OnClick", function(_, mouseButton) buttonClick(mouseButton) end)
    mini:SetScript("OnEnter", buttonTooltip)
    mini:SetScript("OnLeave", function() GameTooltip:Hide() end)
    local function follow()
        local mx, my = Minimap:GetCenter()
        local cx, cy = GetCursorPosition()
        local scale = Minimap:GetEffectiveScale()
        if type(db.minimap) ~= "table" then db.minimap = {} end
        db.minimap.angle = math.deg(math.atan2(cy / scale - my, cx / scale - mx)) % 360
        placeButton()
    end
    mini:SetScript("OnDragStart", function(self)
        if not db then return end
        GameTooltip:Hide()
        self:SetScript("OnUpdate", follow)
    end)
    mini:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    mini:SetScript("OnHide", function(self) self:SetScript("OnUpdate", nil) end)
    Minimap:HookScript("OnSizeChanged", placeButton)
end

function GoblinAddonHelper_OnMenuClick(_, mouseButton) buttonClick(mouseButton) end
function GoblinAddonHelper_OnMenuEnter(_, owner) buttonTooltip(owner) end
function GoblinAddonHelper_OnMenuLeave() GameTooltip:Hide() end

local function flush()
    setup()
    for _, p in ipairs(pending) do store(p[1], p[2], p[3]) end
    pending = {}
    for _, e in ipairs(pendingLog) do addLine(e) end
    pendingLog = {}
    if mini then placeButton() end
    updateButton()
end

-- ── where the errors come from ──
local frame = CreateFrame("Frame")
local events = {}
frame:SetScript("OnEvent", function(_, event, ...) events[event](...) end)

-- This window replaces Blizzard's while the helper catches the errors: Blizzard's (same place, same layer) would
-- otherwise open on top of it. The error still goes on to Blizzard's handler (its logging); only the frame is hidden.
local blizzHooked = false
local function hideBlizzard()
    if blizzHooked or not CATCH or not ScriptErrorsFrame then return end
    blizzHooked = true
    -- only while this window shows: if it failed to open, Blizzard's still shows the error
    ScriptErrorsFrame:HookScript("OnShow", function(f) if win:IsShown() then f:Hide() end end)
    if ScriptErrorsFrame:IsShown() and win:IsShown() then ScriptErrorsFrame:Hide() end
end
hideBlizzard()

function events.ADDON_LOADED(name)
    if name == ADDON then
        flush()
    end
    hideBlizzard()   -- Blizzard's error window may load after the helper
    if db and blizzHooked then
        frame:UnregisterEvent("ADDON_LOADED")
    end
end

-- a new error: open the window on the newest, or (already open) stay on the error being read and update the
-- count. An error during loading (login, /reload) waits until a second after entering the world – the game closes
-- windows like this one when the loading screen goes; in combat it waits until combat ends.
local waiting, inWorld, worldWait = false, false, false
popup = function()
    if not inWorld then
        worldWait = true
        return
    end
    if InCombatLockdown and InCombatLockdown() then
        if not waiting then
            waiting = true
            frame:RegisterEvent("PLAYER_REGEN_ENABLED")
        end
        return
    end
    showError(win:IsShown() and win.index or nil)
end
function events.PLAYER_ENTERING_WORLD()
    if inWorld then return end
    frame:UnregisterEvent("PLAYER_ENTERING_WORLD")
    local function go()
        inWorld = true
        if mini then placeButton() end   -- the UI addons have set the minimap's shape and size by now
        if worldWait then
            worldWait = false
            local ok, err = pcall(popup)
            if not ok then print(PREFIX .. "error window: " .. tostring(err)) end
        end
    end
    if C_Timer then C_Timer.After(1, go) else go() end
end
frame:RegisterEvent("PLAYER_ENTERING_WORLD")

function events.PLAYER_REGEN_ENABLED()
    waiting = false
    frame:UnregisterEvent("PLAYER_REGEN_ENABLED")
    popup()
end

local blocked = {}
function events.ADDON_ACTION_FORBIDDEN(name, func)
    name = (name and name ~= "") and name or "<name>"
    if blocked[name] then return end
    blocked[name] = true
    store(("[ADDON_ACTION_FORBIDDEN] AddOn '%s' tried to call the protected function '%s'."):format(
        name, (func and func ~= "") and func or "<func>"), debugstack(3), debuglocals and debuglocals(4))
end

function events.ADDON_ACTION_BLOCKED(name, func)
    name = (name and name ~= "") and name or "<name>"
    if blocked[name] then return end
    blocked[name] = true
    store(("[ADDON_ACTION_BLOCKED] AddOn '%s' tried to call the protected function '%s'."):format(
        name, (func and func ~= "") and func or "<func>"), debugstack(3), debuglocals and debuglocals(4))
end

-- Lua warnings (bad anchors, XML, …) open Blizzard's error window too, but never pass the error handler
function events.LUA_WARNING(text)
    if issecret(text) then
        store(text)
    else
        store("[LUA_WARNING] " .. tostring(text or ""))
    end
end

frame:RegisterEvent("ADDON_LOADED")
if CATCH then
    frame:RegisterEvent("ADDON_ACTION_FORBIDDEN")
    frame:RegisterEvent("ADDON_ACTION_BLOCKED")
    frame:RegisterEvent("LUA_WARNING")
end

if CATCH and C_ScriptErrors and Enum and Enum.ScriptErrorType then
    -- 12.2 and later: the game sends every error as an event (any number of frames can listen)
    local prefixes = {
        [Enum.ScriptErrorType.Xml] = "XML_ERROR: ",
        [Enum.ScriptErrorType.Toc] = "TOC_ERROR: ",
        [Enum.ScriptErrorType.Runtime] = "RUNTIME_ERROR: ",
    }
    function events.SCRIPT_ERROR(errorType, text, stack, locals)
        if not issecret(text) and prefixes[errorType] then
            text = prefixes[errorType] .. tostring(text or "")
        end
        store(text, stack ~= "" and stack or nil, locals ~= "" and locals or nil)
    end
    frame:RegisterEvent("SCRIPT_ERROR")
elseif CATCH then
    -- Older clients: our handler first, then the one that was there (Blizzard's display keeps working)
    local previous = geterrorhandler()
    seterrorhandler(function(msg, ...)
        local ok, stack = pcall(debugstack, 3)
        local ok2, locals = pcall(debuglocals or function() end, 4)
        store(msg, ok and stack or nil, ok2 and locals or nil)
        if previous then return previous(msg, ...) end
    end)
end

if type(GoblinAddonHelperDB) == "table" then   -- LoadSavedVariablesFirst: the saved errors are already here
    flush()
end
