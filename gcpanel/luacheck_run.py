"""The luacheck bundled with GoblinAddon: the Lua source in vendor/luacheck run with Lua 5.4 built into lupa (a Python package
with prebuilt wheels for Linux, Windows and Mac). The same flags and the same output as the luacheck program, so
the callers (gitinfo, editor, apicheck) notice no difference. Nothing needs installing.

Runs as a program of its own (proc.luacheck_argv): stdin ("-" = the text in the editor), cwd, os.exit and the timeout then work
as for the ordinary program. Standalone script: imports nothing from gcpanel (started with the path, not -m).
    python3 gcpanel/luacheck_run.py . --formatter plain --codes
lfs (LuaFileSystem, written in C) is replaced by a small version of our own: luacheck only uses attributes, dir,
currentdir and mkdir.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(os.path.dirname(HERE), "vendor", "luacheck")
if getattr(sys, "frozen", False):   # prebuilt program (PyInstaller): the files are next to it
    VENDOR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "vendor", "luacheck")

# lfs in Lua with help from Python (py.*). Errors like lfs: dir raises "cannot open <path>: <error>", attributes returns nil, error.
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
    """Runs luacheck with args (as on the command line). Exits the process with luacheck's own code."""
    try:
        import lupa.lua54 as lupa   # luacheck 1.2.0 is made for Lua 5.1–5.4 (lupa's default is 5.5)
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
    # lupa disables io.popen; luacheck only runs `uname -s` (where the global .luacheckrc is on Mac/Linux)
    lua.execute(POPEN, "Darwin" if sys.platform == "darwin" else "Linux")
    g.package.path = ";".join([_lua_path("?.lua"), _lua_path("?", "init.lua"), str(g.package.path)])
    g.arg = lua.table_from({0: "luacheck", **{i + 1: a for i, a in enumerate(args)}})
    lua.execute('require "luacheck.main"')   # writes the result and exits with os.exit(code)
    sys.exit(0)


if __name__ == "__main__":
    run(sys.argv[1:])
