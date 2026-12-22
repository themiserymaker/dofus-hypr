pragma Singleton
// Colours and sizes for the panels. Colours come from a base16 JSON file named
// by DOFUS_PANEL_COLORS (the Home Manager module writes it); without one the
// panels use a dark palette of their own.
import Quickshell
import Quickshell.Io
import QtQuick

Singleton {
    id: root

    property var c: ({
        base00: "#1e1e2e", base01: "#181825", base02: "#313244", base03: "#45475a",
        base04: "#585b70", base05: "#cdd6f4", base06: "#f5e0dc", base07: "#b4befe",
        base08: "#f38ba8", base09: "#fab387", base0A: "#f9e2af", base0B: "#a6e3a1",
        base0C: "#94e2d5", base0D: "#89b4fa", base0E: "#cba6f7", base0F: "#f2cdcd"
    })

    FileView {
        path: Quickshell.env("DOFUS_PANEL_COLORS") ?? ""
        onLoaded: {
            try { root.c = Object.assign({}, root.c, JSON.parse(text())); }
            catch (e) { console.warn("dofus panels: bad colour file", e); }
        }
    }

    readonly property color background:    c.base00
    readonly property color backgroundAlt: c.base01
    readonly property color scrim:         c.base01
    readonly property color surface:       c.base02
    readonly property color surfaceAlt:    c.base03
    readonly property color border:        c.base04
    readonly property color overlay:       c.base04
    readonly property color text:          c.base05
    readonly property color subtext:       withAlpha(c.base05, 0.75)
    readonly property color accent:        c.base0E
    readonly property color success:       c.base0B
    readonly property color error:         c.base08

    readonly property var fs: ({ xs: 11, sm: 12, md: 14, lg: 16, xl: 20 })
    readonly property var space: ({ xs: 2, sm: 4, md: 8, lg: 12, xl: 16 })
    readonly property int radius: 3
    readonly property int radiusSmall: 2
    readonly property int radiusPill: 3
    readonly property int radiusIsland: 4
    readonly property int gap: space.lg
    readonly property int pad: space.xl
    readonly property string fontFamily: Quickshell.env("DOFUS_PANEL_FONT") ?? "monospace"
    readonly property var surfaceAlpha: ({ island: 0.95, modal: 0.95, backdrop: 0.5, peek: 0.95, solid: 1.0 })

    function withAlpha(color, a) {
        const q = Qt.color(color);
        return Qt.rgba(q.r, q.g, q.b, a);
    }
}
