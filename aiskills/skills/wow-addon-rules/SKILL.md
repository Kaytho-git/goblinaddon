---
name: wow-addon-rules
description: Rules WoW addon code must follow - load order and events, SavedVariables, toc fields, combat lockdown, taint and secure frames, secret values, Edit Mode, performance. Use when writing or changing WoW addon Lua or XML (frames, events, saved settings, anything in combat).
---

# Rules for WoW addon code

Look up any API you are not sure of with the WoW API lookup from your instructions before using it.

## Load order and events
- The toc loads its files in order. Each file starts with `local addonName, ns = ...` and shares data through `ns`,
  not through globals.
- SavedVariables exist from `ADDON_LOADED` with `arg1 == addonName`, not earlier. Fill missing keys with defaults
  there; never overwrite what the user saved. The game writes them at /reload and logout.
- Unit, spell and UI data: from `PLAYER_LOGIN`. `PLAYER_ENTERING_WORLD` fires at every loading screen
  (`isInitialLogin`, `isReloadingUi`).
- Item and spell data may not be cached yet: `Item:CreateFromItemID(id):ContinueOnItemLoad(fn)` or the event
  `GET_ITEM_INFO_RECEIVED` instead of assuming the first call answers.
- Unregister events that are no longer needed.

## Globals and names
- No new globals except what the toc's SavedVariables and slash commands need. Frame names only when needed, and
  then prefixed with the addon's name (they are globals).
- Never replace Blizzard's functions or globals: use `hooksecurefunc(...)` or `frame:HookScript(...)`.

## Combat, taint, secure frames
- Protected actions (Show/Hide/SetPoint/SetAttribute on secure frames, casting, targeting, inviting, changing action
  bars) are blocked in combat: check `InCombatLockdown()` and do it at `PLAYER_REGEN_ENABLED`.
- Clicks that cast or target need secure templates (`SecureActionButtonTemplate`) with attributes set out of combat.
- Taint: addon code that writes to Blizzard's tables, frames or variables can make Blizzard's own protected calls
  fail later (ADDON_ACTION_BLOCKED blaming an addon). Read Blizzard's data, hook instead of replacing, and do not
  move or resize Blizzard's secure frames in combat.
- 12.0+: some combat data is secret to addons in combat (for example health, auras, cooldowns of others). A secret
  value can be passed on and shown but not compared, computed or used as a table key. Look up the API before
  building logic on such values, and test in combat.

## Edit Mode and frames
- Frames that are anchored to (or by) Edit Mode frames must exist before the layout is applied. Do not reposition
  Blizzard's Edit Mode frames in combat.
- Use `BackdropTemplate` for backdrops, and the shared templates (UIPanelButtonTemplate and similar) rather than
  copying Blizzard's XML.

## Performance
- OnUpdate only when needed, and throttled (elapsed time); C_Timer for delays. Cache what does not change, avoid
  creating tables and strings in code that runs often, and stop timers and events when the feature is off.

## toc fields
- `## Interface` (comma list for several versions), `## Title`, `## Notes`, `## Version` (or the packager's
  `@project-version@`), `## SavedVariables` / `## SavedVariablesPerCharacter`, `## Dependencies` /
  `## OptionalDeps`, `## IconTexture`. Files are listed one per line, in load order.
