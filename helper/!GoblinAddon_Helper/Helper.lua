-- GoblinAddon Helper: catches the game's Lua errors for GoblinAddon when BugSack/BugGrabber is not installed.
-- The errors are saved in GoblinAddonHelperDB.errors in the same form as BugGrabberDB.errors (message, stack,
-- locals, time, session, counter); WoW writes the file on /reload and logout, and GoblinAddon reads it then.
-- A short line in the chat says that an error happened. Blizzard's own error display is left as it is.
-- Installed and updated by GoblinAddon (Settings) – changes here are overwritten. The {…} are filled in then.
local ADDON = ...
if BugGrabber then return end   -- BugGrabber catches the errors and GoblinAddon reads its file instead

local MAX_ERRORS = 100          -- the newest are kept
local CHAT_EVERY = 5            -- seconds between two chat lines at most (more errors are counted together)
local L_ONE = "{ONE}"           -- %s = the addon's folder
local L_MANY = "{MANY}"         -- %d = how many
local PREFIX = "|cff4cb782GoblinAddon:|r "

local issecret = issecretvalue or function() return false end
local db, session
local pending = {}              -- errors before the saved variables are loaded (without LoadSavedVariablesFirst)

local function setup()
    if db then return end
    GoblinAddonHelperDB = type(GoblinAddonHelperDB) == "table" and GoblinAddonHelperDB or {}
    db = GoblinAddonHelperDB
    if type(db.errors) ~= "table" then db.errors = {} end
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

local function flush()
    setup()
    for _, p in ipairs(pending) do store(p[1], p[2], p[3]) end
    pending = {}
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
frame:RegisterEvent("ADDON_ACTION_FORBIDDEN")
frame:RegisterEvent("ADDON_ACTION_BLOCKED")

if C_ScriptErrors and Enum and Enum.ScriptErrorType then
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
else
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
