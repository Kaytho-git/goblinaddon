"""Ny addon utan GitHub, som en ny användare: planen räknas ut utan ändringar, sedan körs exakt den."""
import os

from conftest import git
from gcpanel import newaddon, registry, release


def _plan(name, **kw):
    reg = registry.load()
    args = dict(title="Test", notes="A test", slug=name, interface="110207")
    args.update(kw)
    return newaddon.plan(reg, name, **args)


def test_plan_changes_nothing(workspace):
    before = open(registry.REGISTRY).read()
    p, a = _plan("DryRun")
    assert p.ok, p.blockers
    assert not os.path.exists(a.workdir)
    assert open(registry.REGISTRY).read() == before
    text = release.describe(p, a)
    assert "DryRun.toc" in text and "addons.json" in text


def test_create_and_save_version(workspace):
    p, a = _plan("Goblin")
    release.execute(p, a)
    assert sorted(f for f in os.listdir(a.workdir) if f != ".git") == ["AGENTS.md", "CLAUDE.md", "Goblin.lua", "Goblin.toc",
                                                                       "docs"]
    # reglerna står en gång (AGENTS.md, kort), CLAUDE.md hämtar in dem, detaljerna i docs/notes.md
    agents = open(os.path.join(a.workdir, "AGENTS.md")).read()
    assert len(agents.encode()) < 2048 and newaddon.DETAILS_FILE in agents
    assert open(os.path.join(a.workdir, "CLAUDE.md")).read().strip() == "@AGENTS.md"
    assert os.path.isfile(os.path.join(a.workdir, "docs", "notes.md"))
    assert "docs/notes.md" in git(a.workdir, "ls-files")
    assert git(a.workdir, "log", "--format=%s") == "Initial commit"
    reg = registry.load()
    added = reg.get("Goblin")
    assert added and added.repo == "" and added.workdir == a.workdir
    toc = open(os.path.join(a.workdir, "Goblin.toc")).read()
    assert "## Interface: 110207" in toc
    # utan valet läggs ingen anteckningsfil till och inget skrivs i exclude
    assert newaddon.NOTES_FILE not in open(os.path.join(a.gitdir, "info", "exclude")).read()
    assert newaddon.NOTES_FILE not in agents

    # "Spara version" (ingen GitHub): en commit på datorn, ingen push
    assert not release.push_plan(added, "Nothing").ok
    with open(os.path.join(a.workdir, "Goblin.lua"), "a") as f:
        f.write("-- changed\n")
    open(os.path.join(a.workdir, "New.lua"), "w").close()
    p = release.push_plan(added, "Second")
    assert p.ok and not any("push" in argv for _, argv in p.commands)
    release.execute(p, added)
    assert git(a.workdir, "log", "--format=%s") == "Second\nInitial commit"
    assert git(a.workdir, "status", "--porcelain") == ""


def test_blockers(workspace):
    assert not _plan("1bad")[0].ok                   # börjar med siffra
    assert not _plan("Bad name")[0].ok
    p, a = _plan("Twice")
    release.execute(p, a)
    p2, _ = _plan("Twice")
    assert any("already" in b for b in p2.blockers)


def test_no_shell_in_steps(workspace):
    """Inga steg via sh/bash/cmd – de finns inte på alla system."""
    p, a = _plan("NoShell", notes_file=True)
    assert p.ok
    for _, argv in p.first + p.commands:
        if not callable(argv):
            assert argv[0] not in ("sh", "bash", "cmd", "powershell"), argv
    text = release.describe(p, a)
    assert newaddon.NOTES_FILE in text and "$ sh" not in text


def test_notes_file_when_chosen(workspace):
    """latest-added.txt bara när användaren kryssar i: filen, raden i exclude (utan sh) och regeln i AGENTS.md."""
    p, a = _plan("Noted", notes_file=True)
    assert p.ok, p.blockers
    assert newaddon.NOTES_FILE in release.describe(p, a)
    release.execute(p, a)
    assert os.path.isfile(os.path.join(a.workdir, newaddon.NOTES_FILE))
    assert open(os.path.join(a.gitdir, "info", "exclude")).read().splitlines().count(newaddon.NOTES_FILE) == 1
    assert newaddon.NOTES_FILE in open(os.path.join(a.workdir, "AGENTS.md")).read()
    assert git(a.workdir, "status", "--porcelain") == ""      # filen finns men syns inte för git
    assert newaddon.NOTES_FILE not in git(a.workdir, "ls-files")
