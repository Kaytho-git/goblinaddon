-- GoblinAddon Helper, two things for GoblinAddon (WoW writes the file on /reload and logout; GoblinAddon reads it then):
-- 1. The game's Lua errors when BugSack/BugGrabber is not installed: GoblinAddonHelperDB.errors in the same form as
--    BugGrabberDB.errors (message, stack, locals, time, session, counter), and a short line in the chat. Blizzard's
--    own error display is left as it is.
-- 2. A debug log for your own addons: GoblinAddon_Log(...) – like print, but saved, and shown in GoblinAddon on the
--    addon that wrote it. Guard the calls, the helper is optional: if GoblinAddon_Log then GoblinAddon_Log("x", x) end
--    /galog shows the latest log lines in the chat, /galog errors the latest errors.
-- Installed and updated by GoblinAddon (Settings) – changes here are overwritten. The {…} are filled in then.
local ADDON = ...
local CATCH = not BugGrabber    -- BugGrabber catches the errors and GoblinAddon reads its file instead

local MAX_ERRORS = 100          -- the newest are kept
local MAX_LOG = 1000            -- log lines, the newest are kept
local MAX_TEXT = 1000           -- characters in one log line
local CHAT_EVERY = 5            -- seconds between two chat lines at most (more errors are counted together)
local L_ONE = "{ONE}"           -- %s = the addon's folder
local L_MANY = "{MANY}"         -- %d = how many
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

local function announce(msg)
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

local function showErrors()
    local errs = db and db.errors or {}
    if not CATCH then
        print(PREFIX .. "{ERRORS_BUGSACK}")
        return
    end
    if #errs == 0 then
        print(PREFIX .. "{ERRORS_EMPTY}")
        return
    end
    for i = math.max(1, #errs - 4), #errs do
        local e = errs[i]
        local msg = tostring(e.message or ""):gsub("^[%.%w]*/?[Ii]?nterface/AddOns/", ""):match("^[^\n]*")
        print(("%s|cff8b98ad%s ×%d|r %s"):format(PREFIX, date("%H:%M:%S", e.time or 0), e.counter or 1, msg))
    end
end

SLASH_GOBLINADDONLOG1 = "/galog"
SlashCmdList.GOBLINADDONLOG = function(arg)
    if (arg or ""):lower():match("^%s*errors?") then
        showErrors()
        return
    end
    local log = db and db.log or pendingLog
    if #log == 0 then
        print(PREFIX .. "{LOG_EMPTY}")
        return
    end
    for i = math.max(1, #log - 9), #log do
        local e = log[i]
        print(("%s|cff8b98ad%s %s|r %s"):format(PREFIX, date("%H:%M:%S", e.time), e.addon, e.text))
    end
end

local function flush()
    setup()
    for _, p in ipairs(pending) do store(p[1], p[2], p[3]) end
    pending = {}
    for _, e in ipairs(pendingLog) do addLine(e) end
    pendingLog = {}
end

-- ── where the errors come from ──
local frame = CreateFrame("Frame")
local events = {}
frame:SetScript("OnEvent", function(_, event, ...) events[event](...) end)

function events.ADDON_LOADED(name)
    if name == ADDON then
        flush()
        frame:UnregisterEvent("ADDON_LOADED")
    end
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

frame:RegisterEvent("ADDON_LOADED")
if CATCH then
    frame:RegisterEvent("ADDON_ACTION_FORBIDDEN")
    frame:RegisterEvent("ADDON_ACTION_BLOCKED")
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
