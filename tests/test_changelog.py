"""changelog.py: the draft and the five styles."""
import pytest

from gcpanel import changelog

ENTRIES = [("added", "A new button"), ("fixed", 'The "bug"')]
DATE = "2026-12-19"


def test_parse_draft():
    text = "added: Ny knapp\n- fixed : Felet\n\n• bara text\n"
    assert changelog.parse_draft(text) == [("added", "Ny knapp"), ("fixed", "Felet"), ("changed", "bara text")]


def test_format_draft_roundtrip():
    assert changelog.parse_draft(changelog.format_draft(ENTRIES)) == ENTRIES


def test_txt_unreleased():
    text = "Unreleased\n----------\n\n- Old note\n  continued\n\n1.0.0\n-----\n\n- First\n"
    assert changelog.unreleased(text) == [("changed", "Old note continued")]
    new = changelog.apply("txt-underline-unreleased", text, "1.1.0", DATE, ENTRIES)
    assert new.startswith("Unreleased\n----------\n")
    assert "1.1.0\n-----\n\n- A new button\n- The \"bug\"\n" in new
    assert new.index("1.1.0") < new.index("1.0.0")


def test_txt_unreleased_missing():
    with pytest.raises(ValueError):
        changelog.apply("txt-underline-unreleased", "1.0.0\n-----\n", "1.1.0", DATE, ENTRIES)


def test_txt_dated():
    text = "1.0.0 - 2026-01-01\n------------------\n- First\n"
    new = changelog.apply("txt-dated-underline", text, "1.1.0", DATE, ENTRIES)
    assert new.startswith("1.1.0 - 2026-12-19\n------------------\n- A new button\n")
    assert new.endswith(text)


def test_md_kinds():
    text = "# Changelog\n\n## 1.0.0 - 2026-01-01\n\n- First\n"
    new = changelog.apply("md-dated-kinds", text, "1.1.0", DATE, ENTRIES)
    assert "## 1.1.0 - 2026-12-19\n\n- **Added:** A new button\n- **Fixed:** The \"bug\"\n\n## 1.0.0" in new
    assert new.startswith("# Changelog\n\n")


def test_md_plain():
    text = "## 1.0.0\n\n- First\n"
    new = changelog.apply("md-plain", text, "1.1.0", DATE, ENTRIES)
    assert new.startswith("## 1.1.0\n\n- A new button\n")


def test_lua_table_escapes_quotes():
    text = 'Changelog = {\n    {\n        version = "1.0.0",\n    },\n}\n'
    new = changelog.apply("lua-table", text, "1.1.0", DATE, ENTRIES)
    assert 'version = "1.1.0",' in new
    assert '{ "fixed", "The \\"bug\\"" },' in new
    assert new.index("1.1.0") < new.index("1.0.0")


@pytest.mark.parametrize("style", sorted(changelog.STYLES))
def test_every_style_needs_an_earlier_entry(style):
    with pytest.raises(ValueError):
        changelog.apply(style, "nothing here\n", "1.0.0", DATE, ENTRIES)


def test_latest_entry_example():
    text = "## 1.1.0\n\n- B\n\n## 1.0.0\n\n- A\n"
    assert changelog.latest_entry_example("md-plain", text) == "## 1.1.0\n\n- B"
