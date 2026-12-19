"""wowapi.py: the index is fetched only from the sources (Ketho + wow-ui-source), never from Kakan's (GOBLINCAKES) folder.
No network: _get and build_index are swapped out."""
import json
import os
import time

import pytest

from gcpanel import wowapi

FAKE = {"fetched": 0, "widgets": {"Frame": {}}, "globals": {f"F{i}": {} for i in range(1200)}}


@pytest.fixture
def index_dir(tmp_path, monkeypatch):
    d = tmp_path / "wowapi"
    monkeypatch.setattr(wowapi, "DATA", str(d))
    monkeypatch.setattr(wowapi, "INDEX", str(d / "index.json"))
    return d


@pytest.fixture
def fake_sources(monkeypatch):
    calls = []

    def get(url, timeout=120):
        calls.append(url)
        return b"-- lua"

    def build(archive, ketho):
        return {**FAKE, "fetched": int(time.time())}
    monkeypatch.setattr(wowapi, "_get", get)
    monkeypatch.setattr(wowapi, "build_index", build)
    return calls


def test_never_reads_goblincakes(index_dir, fake_sources, tmp_path, monkeypatch):
    """A newer index in Kakan's folder is not used: without network there is no index at all."""
    monkeypatch.setenv("HOME", str(tmp_path))
    kakan = tmp_path / ".local" / "share" / "goblincakes" / "wowapi" / "index.json"
    kakan.parent.mkdir(parents=True)
    kakan.write_text(json.dumps({**FAKE, "fetched": int(time.time())}))
    before = kakan.read_text()
    assert wowapi.ensure(110207, net=False) == ""
    assert not os.path.exists(wowapi.INDEX)
    assert wowapi.info() is None
    assert kakan.read_text() == before
    assert not hasattr(wowapi, "KAKAN")


def test_fetch_from_sources(index_dir, fake_sources):
    assert wowapi.needed(110207) == "missing"
    assert wowapi.ensure(110207) == "fetched"
    assert len(fake_sources) == len(wowapi.KETHO_FILES) + 1
    assert any("wow-ui-source" in u for u in fake_sources)
    assert wowapi.info()["interface"] == 110207
    assert wowapi.needed(110207) == ""
    assert wowapi.ensure(110207) == ""          # current: no new fetch
    assert len(fake_sources) == len(wowapi.KETHO_FILES) + 1


def test_new_patch_fetches_again(index_dir, fake_sources):
    wowapi.ensure(110207)
    assert wowapi.needed(110300) == "patch"
    assert wowapi.ensure(110300) == "fetched"
    assert wowapi.info() == {"fetched": wowapi.info()["fetched"], "interface": 110300, "early": True}


def test_old_index(index_dir, fake_sources):
    wowapi.ensure(110207)
    wowapi._set_info(int(time.time()) - wowapi.MAX_AGE - 10, 110207, False)
    assert wowapi.needed(110207) == "old"


def test_bad_sources_keep_old_index(index_dir, fake_sources, monkeypatch):
    wowapi.ensure(110207)
    monkeypatch.setattr(wowapi, "build_index", lambda a, k: {"fetched": 1, "widgets": {}, "globals": {}})
    assert wowapi.ensure(110207, force=True) == "the sources did not look as expected"
    assert wowapi.info()["interface"] == 110207


def test_no_network(index_dir, monkeypatch):
    def offline(url, timeout=120):
        raise OSError("Network is unreachable")
    monkeypatch.setattr(wowapi, "_get", offline)
    assert "unreachable" in wowapi.ensure(110207)
    assert not os.path.exists(wowapi.INDEX)
