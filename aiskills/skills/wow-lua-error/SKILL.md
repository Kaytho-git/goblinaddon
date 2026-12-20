---
name: wow-lua-error
description: Fix a Lua error, Lua warning or ADDON_ACTION_BLOCKED/FORBIDDEN from World of Warcraft in this addon. Use when the prompt has a WoW error message, a stack like "[Interface/AddOns/...]:123:", or says Lua error.
---

# Fixing a WoW Lua error in few steps

Goal: find the cause with as little reading as possible. Do not read the whole repo.

1. **Start at the top line**: `Folder/File.lua:LINE: message`. `Interface/AddOns/<Folder>/x.lua` is `<Folder>/x.lua`
   in the repo, or `x.lua` when the repo is the addon folder itself. Read only that file around the line (about 40
   lines each way).
2. **Use the report before guessing**: the stack lists the callers, newest first (read a caller only if the top
   line does not explain it). The locals show the values when it broke. The count and the session show whether it
   happens every time or once.
3. **Look up what you are not sure of** with the WoW API lookup from your instructions (`... --api NAME`), several
   names in one call. It knows the current patch, including old name → new.
4. **Fix the cause, small**: keep the file's style, change no more than needed, no new globals.
5. **When the cause is still unclear**: add guarded log lines where the values matter,
   `if GoblinAddon_Log then GoblinAddon_Log("label", value) end`, and ask the user to /reload and do it again.
   Remove those lines when it is solved.
6. **Answer in 1–3 sentences**: what was wrong, what you changed, and how to test it (usually /reload and the
   same action in the game). Never commit.

## Common messages

| Message | Usual cause |
|---|---|
| attempt to index a nil value (field/local/global 'x') | `x` does not exist yet: load order (toc order, before ADDON_LOADED/PLAYER_LOGIN), SavedVariables not loaded yet, or an API returned nil (item/spell not cached, unit does not exist, not in a group) |
| attempt to call a nil value (global/field 'X') | the API was removed or renamed in a patch (look it up), or the function is defined later in the file or in a file the toc loads later |
| attempt to compare / perform arithmetic on a nil value | a return value missing: check the API's signature, it may return a table now |
| bad argument #n to 'X' | wrong type or count: check the signature with the lookup |
| ADDON_ACTION_BLOCKED / ADDON_ACTION_FORBIDDEN 'Fn()' | a protected function called in combat, or from code that taints Blizzard's: see the skill wow-addon-rules |
| [LUA_WARNING] Couldn't find region named 'X' | a frame used by name (anchor, Edit Mode layout) before it is created |
| script ran too long | too much work in one go: spread it out (C_Timer.After, fewer events, throttle OnUpdate) |
| a message about a secret value (12.0+) | the value is secret (combat data) and cannot be compared or computed: show it as it is, or get it another way (look it up) |

## When the error is not in this addon's files

Only `Blizzard_*` files in the stack: look for this addon's frame names or functions in the message and the stack
(anchoring to Blizzard frames, hooks, Edit Mode). If nothing of this addon is there, say it is probably another
addon or the game, and do not change code.
