// What an addon needs, shared by the list (AddonList) and the addon page: [short, long, kind] per item.
// Kind: bad (error, red) · release (unreleased, accent) · push (not pushed, blue) · warn (changed files, yellow).
// Empty list = all done – then no state is shown at all, only the version.
.pragma library

function items(a, iface) {
    if (!a || !a.loaded)
        return [];
    const l = [];
    const n = x => x ? x.length : 0;
    if (a.error) l.push([qsTr("error"), qsTr("Error: %1").arg(a.error), "bad"]);
    if (a.behind) l.push([qsTr("%1 behind GitHub").arg(a.behind), qsTr("origin/%1 is %2 commits ahead – press Pull to see what differs.").arg(a.branch).arg(a.behind), "bad"]);
    if (n(a.tocMissing)) l.push([qsTr("toc lacks %1").arg(iface), qsTr("toc without %1: %2").arg(iface).arg(a.tocMissing.join(", ")), "bad"]);
    if (a.bugs) l.push([a.bugs === 1 ? qsTr("1 Lua error") : qsTr("%1 Lua errors").arg(a.bugs), a.bugs === 1 ? qsTr("1 Lua error from the game.") : qsTr("%1 Lua errors from the game.").arg(a.bugs), "bad"]);
    if (a.base && !a.base.installed) l.push([qsTr("%1 missing").arg(a.base.base), qsTr("%1 builds on %2, which is not in AddOns.").arg(a.name).arg(a.base.base), "bad"]);
    if (a.base && a.base.changed) l.push([qsTr("%1 updated").arg(a.base.base), qsTr("%1 was updated (%2 → %3) – check that what %4 uses still exists.").arg(a.base.base).arg(a.base.seen || "?").arg(a.base.now || "?").arg(a.name), "warn"]);
    if (n(a.libsMissing)) l.push([qsTr("libraries missing"), qsTr("The code uses libraries the addon does not include: %1. Players get \"Cannot find a library instance\".").arg(a.libsMissing.join(", ")), "bad"]);
    if (a.build && a.build.state === "failed") l.push([qsTr("upload failed"), qsTr("The upload of %1 to CurseForge failed on GitHub – see the log.").arg(a.build.tag), "bad"]);
    if (a.build && a.build.state === "running") l.push([qsTr("uploading"), qsTr("GitHub is uploading %1 to CurseForge …").arg(a.build.tag), "release"]);
    if (a.luacheck) l.push(["luacheck " + a.luacheck, qsTr("luacheck has %1 warnings.").arg(a.luacheck), "bad"]);
    if (a.release && n(a.sinceTag) && !a.noRelease)   // noRelease: marked as needing no release (gcpanel/norelease.py)
        l.push([qsTr("%1 unreleased").arg(n(a.sinceTag)), (n(a.sinceTag) === 1 ? qsTr("1 commit is not released yet (since %1).") : qsTr("%1 commits are not released yet (since %2).").arg(n(a.sinceTag))).arg(a.tag), "release"]);
    if (n(a.unpushed))
        l.push([qsTr("%1 not pushed").arg(n(a.unpushed)), n(a.unpushed) === 1 ? qsTr("1 commit is not pushed.") : qsTr("%1 commits are not pushed.").arg(n(a.unpushed)), "push"]);
    if (n(a.tracked))
        l.push([qsTr("%1 changed files").arg(n(a.tracked)), qsTr("Changed but not committed: %1").arg(a.tracked.slice(0, 8).join(", ") + (n(a.tracked) > 8 ? " …" : "")), "warn"]);
    return l;
}

function needs(a, iface) {
    return items(a, iface).length > 0;
}

function color(kind, accent) {
    return kind === "bad" ? accent.errorBright : kind === "release" ? accent.text : kind === "push" ? "#6FA8F0" : "#E3A64B";
}

// "2026-12-01" → "12-01" this year, otherwise the whole date
function shortDate(d) {
    return d && d.slice(0, 4) === String(new Date().getFullYear()) ? d.slice(5) : (d || "");
}
