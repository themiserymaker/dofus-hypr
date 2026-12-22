// A class emblem, or nothing when the class or its icon is missing.
import QtQuick
import "../../services"   // DofusClasses

Item {
    id: root
    property string cls: ""
    property color color: "transparent"   // kept for callers; tinting is not supported
    property int size: 20
    visible: cls !== "" && DofusClasses.iconFor(cls) !== ""
    implicitWidth: size
    implicitHeight: size

    Image {
        anchors.fill: parent
        source: DofusClasses.iconFor(root.cls)
        sourceSize.width: root.size * 2
        sourceSize.height: root.size * 2
        fillMode: Image.PreserveAspectFit
        asynchronous: true
    }
}
