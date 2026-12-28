"""The popups' text for the Qt window: plans and diffs as coloured HTML (QML's RichText).
The colours follow GOBLINCAKES v2: text #E6ECF5, muted #8B98AD, green #4CB782, yellow #E5A50A."""
import html

from .i18n import t as tr

ADD, DEL, HUNK, DIM, TEXT, WARN = "#4CB782", "#F07A6A", "#B48EF0", "#8B98AD", "#E6ECF5", "#E5A50A"


def _span(line, color, bold=False, size=None, above=0):
    style = f"color:{color};" + ("font-weight:600;" if bold else "") + (f"font-size:{size}px;" if size else "")
    pad = f"<div style='margin-top:{above}px'></div>" if above else ""
    return f"{pad}<span style='{style}'>{html.escape(line) or '&nbsp;'}</span>"


def _wrap(rows):
    return ("<div style=\"font-family:'IBM Plex Mono'; white-space:pre-wrap;\">" + "<br>".join(rows) + "</div>")


def plan_html(text, accent):
    """release.describe(...) as coloured text: the heading, STOP, Note, the steps, the diffs."""
    rows, section = [], ""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i == 0:
            rows.append(_span(line, TEXT, bold=True))
        elif i == 1 and set(line) == {"="}:
            continue
        elif line in (tr("STOP:"), tr("Note:"), tr("Steps, in order:"), tr("Files already changed that are included:")):
            section = line
            rows.append(_span(line, accent if line == tr("STOP:") else WARN if line == tr("Note:") else DIM, bold=True))
        elif line.startswith("  ✗"):
            rows.append(_span(line, accent, bold=True))
        elif line.startswith("  !"):
            rows.append(_span(line, WARN))
        elif line.startswith("       $ "):
            rows.append(_span(line, DIM))
        elif line.startswith(("--- a/", "+++ b/")):
            if line.startswith("--- "):
                rows.append(_span("▸ " + line[6:], TEXT, bold=True, above=6))
        elif line.startswith("@@"):
            rows.append(_span(line, HUNK))
        elif line.startswith("+"):
            rows.append(_span(line, ADD))
        elif line.startswith("-"):
            rows.append(_span(line, DEL))
        else:
            rows.append(_span(line, TEXT if section == tr("Steps, in order:") else "#C3CCDA"))
    return _wrap(rows)


def recent_html(text, accent):
    """gitinfo.recent(...) (git log -p with @@commit lines) as coloured text."""
    rows, subject_next = [], False
    lines = text.splitlines()
    if len(lines) > 6000:
        lines = lines[:6000] + ["… (avkortat)"]
    for line in lines:
        if line.startswith("@@commit "):
            rows.append(_span(line[len("@@commit "):], accent, bold=True, above=10 if rows else 0))
            subject_next = True
        elif subject_next:
            rows.append(_span(line, TEXT, bold=True))
            subject_next = False
        elif line.startswith("diff --git"):
            rows.append(_span("▸ " + line.split(" b/", 1)[-1], TEXT, bold=True, above=6))
        elif line == "---" or line.startswith(("index ", "--- ", "+++ ", "new file mode", "deleted file mode")):
            continue
        elif line.startswith("@@"):
            rows.append(_span(line, HUNK))
        elif line.startswith("+"):
            rows.append(_span(line, ADD))
        elif line.startswith("-"):
            rows.append(_span(line, DEL))
        else:
            rows.append(_span(line, DIM))
    return _wrap(rows) if rows else "<span style='color:#8B98AD'>" + tr("No commits yet.") + "</span>"


def hunks_html(lines, more=""):
    """The hunks of one file (livechanges.files) as coloured text; more = the last line when it was cut."""
    colors = {"+": ADD, "-": DEL, "@": HUNK}
    rows = [_span(line, colors.get(line[:1], DIM)) for line in lines]
    if more:
        rows.append(_span(more, WARN))
    return _wrap(rows) if rows else ""


def _md_line(line, accent):
    """A line from the AI report (simple markdown) → span."""
    s = line.rstrip()
    plain = s.replace("**", "").replace("`", "")
    if s.lstrip().startswith("#"):
        return _span(plain.lstrip("# "), TEXT, bold=True, above=4)
    if plain.lstrip().startswith(("- ", "* ")):
        ind = len(plain) - len(plain.lstrip())
        return _span(" " * ind + "• " + plain.lstrip()[2:], "#C3CCDA")
    return _span(plain, "#C3CCDA")


def _short(x, n=130):
    """A finding from wowapi on one line: the first sentence (the AI gets the whole text)."""
    x = x.split(" – ")[0].split(". ")[0]
    return x if len(x) <= n else x[:n - 1] + "…"


def api_html(check, report, running, report_running, step, accent, ai_name, interface):
    """The patch box's upper part: the API check (apicheck.py) and the AI report (patchreport.py)."""
    rows = [_span(tr("What changed in the patch"), TEXT, bold=True)]
    if running:
        rows.append(_span(tr("Fetching the game's API and checking the addons …"), DIM))
    elif not check:
        rows.append(_span(tr("Not checked for {interface} yet.", interface=interface), DIM))
    else:
        if check.get("error"):
            rows.append(_span(tr("Could not fetch ({error}) – checked against what was there.",
                                 error=check["error"][:160]), WARN))
        prev = check.get("previous")
        if prev:
            rows.append(_span(tr("Compared with {prev}: {removed} names removed, {added} new.",
                                 prev=prev, removed=check.get("removed_count", 0), added=check.get("added_count", 0)), "#C3CCDA"))
            if not check.get("removed_count") and not check.get("added_count"):
                rows.append(_span(tr("No difference yet – the sources (wow-ui-source) are often updated a day after the patch. Check again later."), WARN))
            gone = (check.get("removed") or {}).get("functions", []) + (check.get("removed") or {}).get("events", [])
            if gone:
                rows.append(_span(tr("Removed: ") + ", ".join(gone), DIM))
        else:
            rows.append(_span(tr("First check: saved to compare with at the next patch. Below: names the game does not have now."), DIM))
        fine = 0
        for name, r in (check.get("addons") or {}).items():
            uses, sure, maybe = r.get("uses") or {}, r.get("sure") or [], r.get("maybe") or []
            if not uses and not sure and not maybe:
                fine += 1
                continue
            rows.append(_span("▸ " + name, TEXT, bold=True, above=6))
            rows += [_span(f"  ✗ {tr('uses removed')} {n} – {w}", accent) for n, w in uses.items()]
            rows += [_span("  ✗ " + _short(x), accent) for x in sure]
            rows += [_span("  ? " + _short(x), WARN) for x in maybe[:5]]
            if len(maybe) > 5:
                rows.append(_span("  " + tr("… and {n} more uncertain", n=len(maybe) - 5), DIM))
        if fine:
            rows.append(_span(tr("{n} addons without findings.", n=fine), ADD, above=6))
    rows.append(_span(tr("{ai}'s report", ai=ai_name), TEXT, bold=True, above=14))
    if report_running:
        rows.append(_span(tr("Working …") + (" " + step if step else ""), DIM))
    elif not report:
        rows.append(_span(tr("Not asked. The button below lets {ai} look at what changed and how it affects your addons (reads only).", ai=ai_name), DIM))
    elif report.get("error"):
        rows.append(_span(report["error"][:300], DEL))
    else:
        rows += [_md_line(x, accent) for x in report.get("text", "").splitlines()]
        aff = report.get("affected")
        if aff is not None:
            rows.append(_span(tr("Affected: ") + (", ".join(aff) or tr("none")), TEXT, bold=True, above=6))
    rows.append(_span(tr("toc"), TEXT, bold=True, above=14))
    return _wrap(rows)
