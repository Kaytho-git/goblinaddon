# luacheck som följer med GoblinAddon

Ändra inte filerna här – byt ut dem mot en ny version i stället.

- `luacheck/` – luacheck **1.2.0** (`src/luacheck` ur https://github.com/lunarmodules/luacheck, tagg `v1.2.0`), MIT, se `LICENSE-luacheck`.
- `argparse.lua` – argparse **0.7.2** (`src/argparse.lua` ur https://github.com/luarocks/argparse), MIT, se `LICENSE-argparse`.

Körs med Lua 5.4 inbyggd i Python-paketet `lupa` (`gcpanel/luacheck_run.py`), så att samma luacheck finns på Linux,
Windows och Mac utan att något installeras. `lfs` (LuaFileSystem, C) ersätts av en liten egen version i
`luacheck_run.py` – luacheck använder bara `attributes`, `dir`, `currentdir` och `mkdir`.
