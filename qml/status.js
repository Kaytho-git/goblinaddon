// Vad en addon behöver, delat av listan (AddonList) och addonsidan: [kort, lång, sort] per sak.
// Sort: bad (fel, rött) · release (osläppt, accent) · push (ej pushat, blått) · warn (ändrade filer, gult).
// Tom lista = allt klart – då visas inget läge alls, bara versionen.
.pragma library

function items(a, iface) {
    if (!a || !a.loaded)
        return [];
    const l = [];
    const n = x => x ? x.length : 0;
    if (a.error) l.push([qsTr("error"), qsTr("Error: %1").arg(a.error), "bad"]);
    if (a.behind) l.push([qsTr("%1 behind GitHub").arg(a.behind), qsTr("origin/%1 is %2 commits ahead – fetch first.").arg(a.branch).arg(a.behind), "bad"]);
    if (n(a.tocMissing)) l.push([qsTr("toc lacks %1").arg(iface), qsTr("toc without %1: %2").arg(iface).arg(a.tocMissing.join(", ")), "bad"]);
    if (a.bugs) l.push([qsTr("%1 Lua errors").arg(a.bugs), a.bugs === 1 ? qsTr("1 Lua error from the game (BugSack).") : qsTr("%1 Lua errors from the game (BugSack).").arg(a.bugs), "bad"]);
    if (a.luacheck) l.push(["luacheck " + a.luacheck, qsTr("luacheck has %1 warnings.").arg(a.luacheck), "bad"]);
    if (a.release && n(a.sinceTag))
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

// "2026-12-01" → "12-01" i år, annars hela
function shortDate(d) {
    return d && d.slice(0, 4) === String(new Date().getFullYear()) ? d.slice(5) : (d || "");
}
