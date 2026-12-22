// A JSON document in $XDG_STATE_HOME/dofus-hypr, kept in sync with the file:
// the Hyprland config and the turn detector read the same one.
import Quickshell
import Quickshell.Io
import QtQuick

Item {
    id: root
    required property string name
    readonly property string path: (Quickshell.env("XDG_STATE_HOME") || (Quickshell.env("HOME") + "/.local/state")) + "/dofus-hypr/" + name + ".json"
    property var data: ({})
    signal changed()

    function get(...keys) {
        let v = root.data;
        for (const k of keys) {
            if (v === undefined || v === null) return undefined;
            v = v[k];
        }
        return v;
    }
    function put(obj) {
        root.data = obj;
        file.setText(JSON.stringify(obj, null, 2) + "\n");
    }
    function set(patch) { put(Object.assign({}, root.data, patch)); }
    function reload() { file.reload(); }

    FileView {
        id: file
        path: root.path
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try { root.data = JSON.parse((text() || "").trim() || "{}"); root.changed(); }
            catch (e) { console.warn("Store(" + root.name + "): bad JSON", e); }
        }
    }
}
