---
name: wow-patch-update
description: Update this addon for a new World of Warcraft patch - removed or renamed API, changed return values, events, XML templates. Use when the user mentions a new patch or expansion, or GoblinAddon's patch check lists API changes.
---

# Updating an addon for a new WoW patch

1. **The toc's `## Interface` line**: GoblinAddon adds the new interface number itself (Add to toc in the app).
   Do not change it unless the user asks. Several numbers separated by commas = several game versions; files like
   `_Mainline.toc` / `_Classic.toc` are per game version.
2. **Find what the code calls**: if GoblinAddon's patch check gave a list, start there. Otherwise grep the Lua and XML
   files for `C_\w+\.\w+`, the global API functions, `RegisterEvent("...")` and `inherits="..."`.
3. **Look them up in one go** with the WoW API lookup from your instructions (`... --api NAME NAME ...`): it answers
   from the new patch, with old name → new. Do not search the web first.
4. **The usual kinds of change**:
   - a global function moved into a `C_` namespace;
   - several return values became one table (`local info = C_X.Get(id); info.name`);
   - an event renamed, removed or with a new payload;
   - an XML template renamed (`inherits`), a mixin or a frame's method changed;
   - something now protected or secret in combat (see the skill wow-addon-rules).
5. **Older game versions**: only if the toc lists them (Classic): keep both paths,
   `if C_X and C_X.Get then … else … end`. Otherwise just use the new API.
6. **Do not** bump the version, write the changelog or tag: the user releases from the app (unless the repo's rules
   say to write the changelog).
7. **Answer briefly**: the list of what changed per file, and what to test in the game (/reload, the features that
   use the changed API).
