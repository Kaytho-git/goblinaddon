"""norelease.py: unreleased commits marked as needing no release – quiet until a new commit comes."""
from gcpanel import backend, norelease


def test_mark_and_new_commit():
    since = [("fe7358e", "Lint comments")]
    assert not norelease.quiet("gp", since)
    norelease.mark("gp", since)
    assert norelease.quiet("gp", since)
    assert not norelease.quiet("gp", [("abc1234", "New feature"), *since])   # a new commit: the warning is back
    assert not norelease.quiet("gp", [])                                     # released: nothing unreleased
    norelease.mark("gp", since, on=False)
    assert not norelease.quiet("gp", since)


def test_status_dot():
    since = [["fe7358e", "Lint comments"]]
    norelease.mark("gp2", since)
    d = {"name": "gp2", "sinceTag": since, "unpushed": [], "tracked": [], "dot": "warn"}
    backend._no_release(d)
    assert d["noRelease"] and d["dot"] == "ok"
    d = {"name": "gp2", "sinceTag": since, "unpushed": [["fe7358e", "x"]], "tracked": [], "dot": "warn"}
    backend._no_release(d)
    assert d["noRelease"] and d["dot"] == "warn"   # not pushed still counts
