"""Läser registret addons.json i arbetsmappen (setup.py)."""
import json
import os
from dataclasses import dataclass, field

from . import setup

PANEL_DIR = setup.PANEL_DIR
STATE_DIR = setup.STATE_DIR
WORKSPACE_DIR = None   # arbetsmappen ({workspace} i registret; äldre register: {wow-tillagg}) – sätts av configure()
REGISTRY = None


def configure():
    """Läser arbetsmappen ur setup.json. False = guiden behövs."""
    global WORKSPACE_DIR, REGISTRY
    WORKSPACE_DIR = setup.workspace()
    REGISTRY = setup.registry_path()
    return bool(REGISTRY)


configure()


@dataclass
class Addon:
    name: str
    repo: str
    workdir: str
    gitdir: str | None
    branch: str
    toc: list
    tag_prefix: str | None
    version_in_toc: bool
    version_files: list = field(default_factory=list)
    changelogs: list = field(default_factory=list)
    release: bool = False
    seasonal: list = field(default_factory=list)
    release_commit: str = "Bump version to {version}"
    builds_on: str = ""        # ett tillägg till någon annans addon (mappen i AddOns): läses, ändras aldrig (basedon.py)

    @property
    def tagged(self):
        return self.tag_prefix is not None

    def path(self, rel):
        return os.path.join(self.workdir, rel)


@dataclass
class Registry:
    wow_root: str
    addons_dir: str
    product: str
    addons: list

    def get(self, name):
        for a in self.addons:
            if a.name == name:
                return a
        return None


def _resolve(s, paths):
    if s is None:
        return None
    return (s.replace("{AddOns}", paths["AddOns"]).replace("{workspace}", WORKSPACE_DIR)
            .replace("{wow-tillagg}", WORKSPACE_DIR))   # äldre namn, läses fortfarande


def load():
    """Registret; tomt (inga addons, ingen WoW-mapp) innan guiden är klar eller om filen saknas."""
    if not REGISTRY or not os.path.isfile(REGISTRY):
        return Registry("", "", "wow", [])
    with open(REGISTRY, encoding="utf-8") as f:
        data = json.load(f)
    paths = data["paths"]
    addons = []
    for d in data["addons"]:
        d = {k: v for k, v in d.items() if not k.startswith("_")}
        d["workdir"] = _resolve(d["workdir"], paths)
        d["gitdir"] = _resolve(d.get("gitdir"), paths)
        d["repo"] = d.get("repo") or ""
        addons.append(Addon(**d))
    return Registry(paths["wow_root"], paths["AddOns"], paths.get("build_info_product", "wow"), addons)
