"""toc.py: the game's build and the toc files' Interface/Version."""
from gcpanel import toc

TOC = "## Interface: 110105, 110200\n## Title: Test\n## Version: 1.2.3\n\nTest.lua\n"


def test_read_build(wow_root):
    assert toc.read_build(wow_root) == ("11.2.7.64978", 110207)
    assert toc.read_build(wow_root, "wow_classic_era") == ("1.15.8.64000", 11508)
    assert toc.read_build(wow_root, "finns_inte") == (None, None)


def test_read_build_no_folder(tmp_path):
    assert toc.read_build(str(tmp_path)) == (None, None)


def test_interface_of():
    assert toc.interface_of("12.0.1.12345") == 120001
    assert toc.interface_of("1.15.8") == 11508


def test_parse():
    assert toc.parse_interfaces(TOC) == [110105, 110200]
    assert toc.parse_version(TOC) == "1.2.3"
    assert toc.parse_interfaces("## Title: X\n") == []
    assert toc.parse_version("## Title: X\n") is None


def test_bump_interface_adds_last():
    new = toc.bump_interface(TOC, 110207)
    assert toc.parse_interfaces(new) == [110105, 110200, 110207]
    assert new.endswith("Test.lua\n")   # the rest untouched


def test_bump_interface_already_there():
    assert toc.bump_interface(TOC, 110200) is None


def test_bump_interface_drops_oldest_retail():
    text = "## Interface: 110000, 110100, 110200\n"
    assert toc.parse_interfaces(toc.bump_interface(text, 110207)) == [110100, 110200, 110207]


def test_bump_interface_keeps_classic():
    text = "## Interface: 11508, 110100, 110200, 110205\n"
    nums = toc.parse_interfaces(toc.bump_interface(text, 110207))
    assert 11508 in nums and 110207 in nums
    assert len([n for n in nums if toc.is_retail(n)]) == toc.MAX_RETAIL


def test_bump_interface_no_line():
    assert toc.bump_interface("## Title: X\n", 110207) is None


def test_set_version_keeps_crlf():
    text = "## Version: 1.0.0\r\n## Title: X\r\n"
    assert toc.set_version(text, "1.0.1") == "## Version: 1.0.1\r\n## Title: X\r\n"
    assert toc.set_version("## Title: X\n", "2.0.0") == "## Title: X\n"
