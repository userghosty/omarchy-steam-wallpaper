pragma ComponentBehavior: Bound
import QtQuick
import qs.Commons as Commons
import qs.Ui

Window {
  id: viewer
  required property PluginStrings strings

  property string previewVideo: ""
  property string previewImage: ""

  color: Commons.Color.background
  flags: Qt.Window | Qt.FramelessWindowHint
  visible: false

  function open(video, image) {
    previewVideo = video
    previewImage = image
    viewer.showFullScreen()
    viewer.requestActivate()
  }

  Loader {
    anchors.fill: parent
    active: viewer.visible
    sourceComponent: PreviewMedia {
      videoUrl: viewer.previewVideo
      imageUrl: viewer.previewImage
    }
  }

  MouseArea {
    anchors.fill: parent
    cursorShape: Qt.PointingHandCursor
    onClicked: viewer.hide()
  }
  Shortcut { sequence: "Escape"; onActivated: viewer.hide() }
  Button {
    scale: viewer.strings.uiScale
    transformOrigin: Item.TopRight
    anchors.top: parent.top
    anchors.right: parent.right
    anchors.margins: Commons.Style.space(16)
    text: "×"
    bordered: true
    tooltipText: viewer.strings.t("close")
    onClicked: viewer.hide()
  }
}
