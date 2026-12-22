import QtQuick
import QtQuick.Layouts

// Lay out in logical units, including the inset, then scale the entire control tree.
ColumnLayout {
  required property real factor
  required property real inset
  property bool fitContent: false
  transformOrigin: Item.TopLeft
  scale: factor
  x: inset * factor
  y: x
  width: Math.max(0, parent.width / factor - 2 * inset)
  height: fitContent ? implicitHeight : Math.max(0, parent.height / factor - 2 * inset)
}
