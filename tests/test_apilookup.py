"""apilookup.py: the WoW API lookup the AI runs (goblinaddon.py --api) – short answers from a small fake index,
and the command is allowed for all three AIs."""
import json
import subprocess
import sys

import pytest

from gcpanel import apilookup, claude_run, proc, wowapi

FAKE = {
    "fetched": 1797676258,
    "functions": {"C_Item.GetItemCount": {"args": ["itemInfo: ItemInfo", "includeBank: bool = false"],
                                          "returns": ["count: number"], "doc": ""},
                  "UnitHealth": {"args": ["unit: UnitToken"], "returns": ["health: number"], "doc": "Current health."}},
    "namespaced": ["C_Item.GetItemCount", "C_Item.GetItemInfo", "C_Container.GetContainerItemInfo"],
    "globals": ["UnitHealth", "CreateFrame", "UIParent"],
    "events": {"BAG_UPDATE": {"payload": ["bagID: BagIndex"], "doc": ""}},
    "event_names": ["BAG_UPDATE", "BAG_UPDATE_COOLDOWN"],
    "widgets": {"Region": {"inherits": [], "methods": ["SetPoint"]},
                "Frame": {"inherits": ["Region"], "methods": ["RegisterEvent", "SetScript"]},
                "Button": {"inherits": ["Frame"], "methods": ["Click", "SetText"]}},
    "method_docs": {"SetPoint": {"args": ["point: FramePoint"], "returns": [], "doc": ""}},
    "deprecated": {"GetContainerItemInfo": "C_Container.GetContainerItemInfo"},
    "examples": {"UIParent": "UIParent:Show()  (Blizzard_UIParent/UIParent.lua)"},
}


@pytest.fixture
def index(tmp_path, monkeypatch):
    d = tmp_path / "wowapi"
    d.mkdir()
    (d / "index.json").write_text(json.dumps(FAKE), encoding="utf-8")
    (d / "index.json.info").write_text(json.dumps({"fetched": FAKE["fetched"], "interface": 120107, "early": False}))
    monkeypatch.setattr(wowapi, "DATA", str(d))
    monkeypatch.setattr(wowapi, "INDEX", str(d / "index.json"))
    monkeypatch.setattr(wowapi, "_loaded", None)
    return d


def test_exact_names(index):
    out = apilookup.lookup(["C_Item.GetItemCount", "BAG_UPDATE", "BAG_UPDATE_COOLDOWN", "UIParent", "string.format"])
    assert out.splitlines()[0].startswith("WoW API (interface 120107")
    assert "C_Item.GetItemCount(itemInfo: ItemInfo, includeBank: bool = false) -> count: number" in out
    assert "event BAG_UPDATE: bagID: BagIndex" in out
    assert "event BAG_UPDATE_COOLDOWN: no payload" in out
    assert "UIParent exists (undocumented)" in out and "UIParent:Show()" in out
    assert "string.format(formatstring, ...) -> string  (Lua 5.1)" in out


def test_old_and_missing_names(index):
    out = apilookup.lookup(["GetContainerItemInfo", "GetItemInfo", "C_Item.GetItemCuont"])
    assert "GetContainerItemInfo is deprecated" in out and "use C_Container.GetContainerItemInfo" in out
    assert "GetItemInfo: not in WoW's API – did you mean: C_Item.GetItemInfo" in out   # the C_ version first
    assert "did you mean: C_Item.GetItemCount" in out


def test_frame_types_and_methods(index):
    out = apilookup.lookup(["Button", "Button:SetPoint", "Button:Nope", ":SetPoint"])
    assert "frame type Button: inherits Frame; own methods: Click, SetText" in out
    assert "Button:SetPoint(point: FramePoint)" in out and "defined on: Region" in out   # inherited is fine
    assert "Button has no method Nope" in out


def test_search(index):
    out = apilookup.lookup(["--search", "item"])
    assert out.splitlines()[1].startswith("search item: C_Item.GetItemCount")   # documented first
    assert "C_Container.GetContainerItemInfo" in out


def test_no_index(tmp_path, monkeypatch):
    monkeypatch.setattr(wowapi, "INDEX", str(tmp_path / "none.json"))
    monkeypatch.setattr(wowapi, "_loaded", None)
    assert "No WoW API index yet" in apilookup.lookup(["UnitHealth"])


def test_command_runs(monkeypatch):
    """The real command (goblinaddon.py --api) answers without starting the window (the test state folder)."""
    import os  # noqa: PLC0415
    from gcpanel import setup  # noqa: PLC0415
    assert setup.TEST_DIR and setup.STATE_DIR.startswith(setup.TEST_DIR)   # never the real state folder
    d = os.path.join(setup.STATE_DIR, "wowapi")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.json"), "w", encoding="utf-8") as f:
        json.dump(FAKE, f)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    try:
        p = subprocess.run([*proc.api_argv(), "UnitHealth"], capture_output=True, timeout=60, **proc.kwargs())
    finally:
        os.remove(os.path.join(d, "index.json"))
    assert p.returncode == 0, p.stderr
    assert "UnitHealth(unit: UnitToken) -> health: number" in p.stdout


def test_stray_arguments_open_no_window():
    """The AI dropped --api (`goblinaddon.py --search WORD`): an answer or the usage, never one more window."""
    def run(*args):
        return subprocess.run([*proc.api_argv()[:-1], *args], capture_output=True, timeout=20, **proc.kwargs())
    p = run("--search", "secret")
    assert p.returncode == 0 and "WoW API" in p.stdout, p.stderr
    for args in (["UnitHealth"], ["--nope"]):
        p = run(*args)
        assert p.returncode == 2 and "--api NAME" in p.stdout, p.stderr
    assert apilookup.stray_args(["-platform", "offscreen"]) is None   # Qt's own: the window starts


def test_allowed_for_every_ai(monkeypatch):
    cmd = proc.api_command()
    a = claude_run._Claude().argv("q", None, False, [], [], "auto")
    assert a[a.index("--allowedTools") + 1] == f"Bash({cmd}:*)"
    allow = json.loads(claude_run.agy_settings("/x"))["permissions"]["allow"]
    assert f"command({cmd})" in allow
    assert cmd in claude_run.panel_note()   # codex: the sandbox may read and run it, the line in the system text is enough


def test_frozen_command(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert proc.api_argv() == [sys.executable, "--api"]
