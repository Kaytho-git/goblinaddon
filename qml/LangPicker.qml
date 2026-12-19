// The language choice (Settings and the guide): one button per language, applies at once (backend.setLanguage → engine.retranslate).
import QtQuick

Row {
    id: lp
    spacing: 8
    readonly property var l: JSON.parse(backend.languages)
    Repeater {
        model: lp.l.list
        Btn {
            required property var modelData
            selected: modelData.id === lp.l.current
            text: modelData.name
            onClicked: if (!selected) backend.setLanguage(modelData.id)
        }
    }
}
