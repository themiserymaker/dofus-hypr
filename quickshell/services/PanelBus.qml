pragma Singleton
// Where a panel goes: the focused monitor, centred.
import Quickshell
import Quickshell.Hyprland
import QtQuick

Singleton {
    id: root

    readonly property string activeScreen: Hyprland.focusedMonitor?.name ?? ""

    function screenObject(name) {
        const screens = Quickshell.screens;
        return screens.find(s => s.name === name) ?? screens[0] ?? null;
    }

    // A box of contentSize, centred on the screen and kept inside it.
    function surfaceBox(screenName, _surfaceId, contentSize) {
        const s = root.screenObject(screenName);
        const w = Math.min(contentSize.width, (s?.width ?? contentSize.width) - 40);
        const h = Math.min(contentSize.height, (s?.height ?? contentSize.height) - 40);
        return { x: Math.round(((s?.width ?? w) - w) / 2), y: Math.round(((s?.height ?? h) - h) / 2), width: w, height: h };
    }
}
