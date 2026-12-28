// Go to file/function (QuickOpen): how well a text matches what was typed. Every letter has to come in order; the name
// itself counts more than its folder/table, the beginning of a word more than the middle, and a shorter text more than a longer.
.pragma library

// -1 = no match, otherwise higher = better. from = where the name itself starts in the text (after the folder/table)
function score(text, query, from) {
    if (!query) return 0;
    const t = text.toLowerCase(), q = query.toLowerCase(), at = from || 0;
    const name = t.slice(at);
    if (name === q) return 10000;
    let i = name.indexOf(q);
    if (i === 0) return 9000 - name.length;
    if (i > 0) return (start(text, at + i) ? 8000 : 7000) - i - name.length;
    i = t.indexOf(q);
    if (i >= 0) return 6000 - t.length;
    let sum = 0, last = -2, p = 0;
    for (const c of q) {
        if (c === " ") continue;
        const j = t.indexOf(c, p);
        if (j < 0) return -1;
        sum += j === last + 1 ? 6 : start(text, j) ? 5 : 1;
        if (j >= at) sum += 1;
        last = j;
        p = j + 1;
    }
    return 1000 + sum * 10 - t.length;
}

// the beginning of a word: first, after a separator, or a capital after a small letter
function start(text, i) {
    if (i === 0) return true;
    const a = text[i - 1], b = text[i];
    return /[\/._:\- #]/.test(a) || (a === a.toLowerCase() && b !== b.toLowerCase());
}

// the best rows, in order; equal ones stay in the order they came
function pick(rows, query, text, from, max) {
    const out = [];
    rows.forEach((r, i) => {
        const s = score(text(r), query, from(r));
        if (s >= 0) out.push([s, i, r]);
    });
    out.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    return out.slice(0, max).map(x => x[2]);
}
