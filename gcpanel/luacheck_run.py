"""luacheck som följer med GoblinAddon: Lua-källkoden i vendor/luacheck körd med Lua 5.4 inbyggd i lupa (Python-paket
med färdiga hjulpaket för Linux, Windows och Mac). Samma flaggor och samma utdata som programmet luacheck, så
anroparna (gitinfo, editor, apicheck) märker ingen skillnad. Inget behöver installeras.

Körs som ett eget program (proc.luacheck_argv): stdin ("-" = texten i editorn), cwd, os.exit och tidsgränsen fungerar då
som för det vanliga programmet. Fristående skript: importerar inget ur gcpanel (startas med sökvägen, inte -m).
    python3 gcpanel/luacheck_run.py . --formatter plain --codes
lfs (LuaFileSystem, skrivet i C) ersätts av en liten egen version: luacheck använder bara attributes, dir,
currentdir och mkdir.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(os.path.dirname(HERE), "vendor", "luacheck")
if getattr(sys, "frozen", False):   # färdigbyggt program (PyInstaller): filerna ligger bredvid
    VENDOR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "vendor", "luacheck")

# lfs i Lua med hjälp från Python (py.*). Fel som lfs: dir kastar "cannot open <sökväg>: <fel>", attributes ger nil, fel.
LFS = r"""
local py = ...
local lfs = {_VERSION = "GoblinAddon lfs"}
function lfs.attributes(path, what)
   local mode, mtime, err = py.stat(path)
   if not mode then return nil, err end
   local t = {mode = mode, modification = mtime}
   if what then return t[what] end
   return t
end
function lfs.dir(path)
   local names, err = py.listdir(path)
   if not names then error("cannot open " .. path .. ": " .. err, 2) end
   local i = 0
   return function() i = i + 1; return names[i] end
end
function lfs.currentdir() return py.getcwd() end
function lfs.mkdir(path)
   local ok, err = py.mkdir(path)
   if ok then return true end
   return nil, err
end
return lfs
"""


POPEN = r"""
local system = ...
local real = io.popen
io.popen = function(cmd, ...)
   if cmd == "uname -s" then
      local done = false
      return {read = function() if done then return nil end; done = true; return system end, close = function() return true end}
   end
   if real then return real(cmd, ...) end
   return nil, "popen not supported"
end
"""


def _lua_path(*parts):
    return os.path.join(VENDOR, *parts).replace("\\", "/")


def run(args):
    """Kör luacheck med args (som på kommandoraden). Avslutar processen med luacheck:s egen kod."""
    try:
        import lupa.lua54 as lupa   # luacheck 1.2.0 är gjort för Lua 5.1–5.4 (lupa:s standard är 5.5)
    except ImportError:
        sys.stderr.write("luacheck: the Python package lupa is missing (pip install lupa)\n")
        sys.exit(4)
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)

    def stat(path):
        try:
            st = os.stat(path)
        except OSError as e:
            return None, None, e.strerror or str(e)
        import stat as s  # noqa: PLC0415
        mode = "directory" if s.S_ISDIR(st.st_mode) else "file" if s.S_ISREG(st.st_mode) else "other"
        return mode, int(st.st_mtime), None

    def listdir(path):
        try:
            return lua.table_from([".", "..", *sorted(os.listdir(path))]), None
        except OSError as e:
            return None, e.strerror or str(e)

    def mkdir(path):
        try:
            os.mkdir(path)
            return True, None
        except OSError as e:
            return None, e.strerror or str(e)

    py = lua.table_from({"stat": stat, "listdir": listdir, "getcwd": os.getcwd, "mkdir": mkdir})
    g = lua.globals()
    g.package.loaded["lfs"] = lua.execute(LFS, py)
    # lupa stänger av io.popen; luacheck kör bara `uname -s` (var den globala .luacheckrc ligger på Mac/Linux)
    lua.execute(POPEN, "Darwin" if sys.platform == "darwin" else "Linux")
    g.package.path = ";".join([_lua_path("?.lua"), _lua_path("?", "init.lua"), str(g.package.path)])
    g.arg = lua.table_from({0: "luacheck", **{i + 1: a for i, a in enumerate(args)}})
    lua.execute('require "luacheck.main"')   # skriver resultatet och avslutar med os.exit(kod)
    sys.exit(0)


if __name__ == "__main__":
    run(sys.argv[1:])
