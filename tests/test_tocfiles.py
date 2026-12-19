"""tocfiles.py: fliken Filer – vad toc/XML laddar, vad som saknas och vad som aldrig laddas."""
from conftest import write
from gcpanel import registry, tocfiles


def test_files(tmp_path):
    w = str(tmp_path)
    write(f"{w}/Tf.toc", "## Title: |cff00ff00Tf|r\n## Interface: 110207\n"
                         "Core.lua\nUI.xml\nLocale\\[TextLocale].lua\nMissing.lua\nRetail.lua [AllowLoadGameType mainline]\n")
    write(f"{w}/Core.lua", "")
    write(f"{w}/UI.xml", '<Ui><!-- <Script file="Old.lua"/> --><Script file="UI.lua"/></Ui>')
    write(f"{w}/UI.lua", "")
    write(f"{w}/Retail.lua", "")
    write(f"{w}/Old.lua", "")
    write(f"{w}/Libs/LibStub/LibStub.lua", "")
    write(f"{w}/Libs/LibStub/LibStub.toc", "")
    write(f"{w}/media/icon.tga", "")
    a = registry.Addon(name="Tf", repo="", workdir=w, gitdir=None, branch="main", toc=["Tf.toc"],
                       tag_prefix=None, version_in_toc=True)
    r = tocfiles.files(a)
    t = r["tocs"][0]
    assert t["title"] == "Tf"
    paths = {f["path"]: f for f in t["files"]}
    assert {"Core.lua", "UI.xml", "UI.lua", "Retail.lua", "Missing.lua"} <= set(paths)
    assert paths["Missing.lua"]["missing"] and not paths["Core.lua"]["missing"]
    assert r["missing"] >= 1
    assert [u["path"] for u in r["unlisted"]] == ["Old.lua"]   # bara i en kommentar → laddas aldrig
    assert r["libsHidden"] >= 1
