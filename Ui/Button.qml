import QtQuick
import QtQuick.Controls as Controls
import qs.Commons as Commons

Controls.AbstractButton {
  id: root
  property string iconText: ""
  property string tooltipText: ""
  property bool bordered: false
  property bool leftAlign: false
  property bool focusable: true
  focusPolicy: focusable ? Qt.StrongFocus : Qt.NoFocus
  property bool selected: false
  readonly property bool hot: hovered
  property color color: Qt.alpha(Commons.Color.accent, down ? 0.32 : hovered || selected ? 0.18 : 0)
  property color foreground: Commons.Color.foreground
  horizontalPadding: 10
  verticalPadding: 6
  opacity: enabled ? 1 : 0.5
  hoverEnabled: true
  Controls.ToolTip.text: tooltipText
  Controls.ToolTip.visible: hovered && !!tooltipText
  contentItem: Text {
    text: root.text || root.iconText
    color: root.foreground
    font.pixelSize: 14
    horizontalAlignment: root.leftAlign ? Text.AlignLeft : Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    elide: Text.ElideRight
  }
  background: Rectangle {
    radius: 6
    color: root.color
    border.width: root.bordered || root.visualFocus ? 1 : 0
    border.color: Qt.alpha(root.foreground, 0.45)
  }
}
