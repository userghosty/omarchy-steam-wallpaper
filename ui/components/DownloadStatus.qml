import QtQuick
import QtQuick.Layouts
import qs.Commons as Commons
import qs.Ui

RowLayout {
  id: root
  readonly property var typeScale: Commons.Style.font
  property string message: ""
  property bool failed: false
  property bool actionVisible: false
  property string actionLabel: ""
  signal actionTriggered()

  visible: message !== ""

  Text {
    Layout.fillWidth: true
    text: root.message
    textFormat: Text.PlainText
    color: root.failed ? Commons.Color.warning : Commons.Color.muted
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
    wrapMode: Text.Wrap
  }

  Button {
    visible: root.actionVisible
    text: root.actionLabel
    bordered: true
    focusable: true
    onClicked: root.actionTriggered()
  }
}
