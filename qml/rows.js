// A list's rows into a ListModel {k: key, d: the row as json}, touching only what differs. With a plain array as the model
// the ListView rebuilds every visible row as soon as the number of rows changes: the whole list blinks (Dec 2026).
// The delegate: `required property string d; readonly property var modelData: JSON.parse(d)`.
.pragma library

// rows that can change, move, come and go; key(row) says which row is the same one as before
function sync(model, rows, key) {
    for (let i = 0; i < rows.length; i++) {
        const k = key(rows[i]), d = JSON.stringify(rows[i]);
        let j = i;
        while (j < model.count && model.get(j).k !== k) j++;
        if (j >= model.count) {
            model.insert(i, { "k": k, "d": d });
            continue;
        }
        if (j !== i) model.move(j, i, 1);
        if (model.get(i).d !== d) model.setProperty(i, "d", d);
    }
    if (model.count > rows.length) model.remove(rows.length, model.count - rows.length);
}

// rows that only grow at the end (the chat): anything else is another chat and starts over
function grow(model, rows) {
    const ds = rows.map(r => JSON.stringify(r));
    let same = model.count <= ds.length;
    for (let i = 0; same && i < model.count; i++) same = model.get(i).d === ds[i];
    if (!same) model.clear();
    const add = ds.slice(model.count).map(d => ({ "k": "", "d": d }));
    if (add.length) model.append(add);
}
