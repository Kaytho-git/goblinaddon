"""Remove addon: the plan changes nothing, without the tick only the list, with the tick the folders too – never anything outside."""
import json
import os

from gcpanel import chatlog, newaddon, registry, release, removeaddon


def _new(name):
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    return registry.load().get(name)


def test_remove_entry_keeps_the_rest():
    text = ('{\n  "_om": "a [ b } c",\n  "addons": [\n    {\n      "name": "A", "x": "[}"\n    },\n'
            '    {\n      "name": "B"\n    },\n    {\n      "name": "C"\n    }\n  ],\n  "after": 1\n}\n')
    for name, left in (("A", ["B", "C"]), ("B", ["A", "C"]), ("C", ["A", "B"])):
        d = json.loads(removeaddon.remove_entry(text, name))
        assert [a["name"] for a in d["addons"]] == left and d["after"] == 1 and d["_om"] == "a [ b } c"
    one = '{"addons": [\n    {"name": "A"}\n  ]}'
    assert json.loads(removeaddon.remove_entry(one, "A"))["addons"] == []


def test_only_the_list(workspace):
    a = _new("KeepFiles")
    before = open(registry.REGISTRY).read()
    p, t = removeaddon.plan(registry.load(), a, delete_files=False)
    assert p.ok and open(registry.REGISTRY).read() == before          # the plan changes nothing
    release.execute(p, t)
    assert registry.load().get("KeepFiles") is None
    assert os.path.isdir(a.workdir) and os.path.isdir(a.gitdir)       # the files remain


def test_delete_files(workspace):
    a = _new("GoneToo")
    os.makedirs(os.path.dirname(chatlog.path("GoneToo")), exist_ok=True)
    open(chatlog.path("GoneToo"), "w").close()
    with open(os.path.join(a.workdir, "New.lua"), "w") as f:
        f.write("-- not saved\n")
    p, t = removeaddon.plan(registry.load(), a, delete_files=True)
    assert p.ok, p.blockers
    assert any("lost" in w for w in p.warnings)                       # unsaved file + only local versions
    text = release.describe(p, t)
    assert a.workdir in text and a.gitdir in text
    release.execute(p, t)
    assert registry.load().get("GoneToo") is None
    assert not os.path.exists(a.workdir) and not os.path.exists(a.gitdir)
    assert not os.path.exists(chatlog.path("GoneToo"))


def test_never_outside(workspace, tmp_path):
    a = _new("Outside")
    a.gitdir = str(tmp_path / "elsewhere.git")
    os.makedirs(a.gitdir)
    p, _ = removeaddon.plan(registry.load(), a, delete_files=True)
    assert not p.ok and os.path.isdir(a.gitdir)
