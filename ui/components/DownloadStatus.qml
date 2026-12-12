import QtQuick
import QtQuick.Layouts
import qs.Commons as Commons
import qs.Commons
import qs.Ui

RowLayout {
  id: root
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
    font.family: Style.font.family
    font.pixelSize: Style.font.body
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
