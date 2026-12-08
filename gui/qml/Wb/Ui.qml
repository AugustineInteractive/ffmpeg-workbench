pragma Singleton
import QtQuick

// Sizes, spacing and timings every component shares (colours are Skin.c).
QtObject {
    // the 4 px grid
    readonly property int s1: 4
    readonly property int s2: 8
    readonly property int s3: 12
    readonly property int s4: 16
    readonly property int s5: 24
    readonly property int s6: 32
    readonly property int radius: 8
    readonly property int radiusSmall: 6
    readonly property int radiusLarge: 12
    readonly property int control: 34      // a field's, a button's height
    readonly property int pageWidth: 980    // a page's content, at most
    // text
    readonly property int textSmall: 12
    readonly property int text: 14
    readonly property int textLarge: 16
    readonly property int title: 22
    readonly property string mono: Qt.platform.os === "windows" ? "Consolas" : "monospace"
    // motion
    readonly property int quick: 120
    readonly property int smooth: 220

    // "Queue: {n} jobs" with {n: 3} -> "Queue: 3 jobs" (core.i18n's placeholders)
    function fmt(text, values) {
        var out = text
        for (var k in values)
            out = out.split("{" + k + "}").join(String(values[k]))
        return out
    }
    function icon(name, colour) {
        return "image://icon/" + name + "?color=" + colour
    }
}
