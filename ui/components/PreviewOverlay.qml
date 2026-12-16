pragma ComponentBehavior: Bound

import QtQuick

MouseArea {
  id: root
  property url videoUrl
  property url imageUrl
  property bool paused: false
  readonly property bool hovering: containsMouse && visible && enabled && !paused
  readonly property bool loaded: motion.status === Loader.Ready
  hoverEnabled: true
  enabled: videoUrl.toString() !== "" || imageUrl.toString() !== ""
  cursorShape: Qt.PointingHandCursor

  Timer {
    interval: 350
    running: root.hovering
    onTriggered: motion.ready = true
  }
  onHoveringChanged: if (!hovering) motion.ready = false

  Loader {
    id: motion
    anchors.fill: parent
    property bool ready: false
    active: ready && root.hovering
    sourceComponent: PreviewMedia {
      videoUrl: root.videoUrl
      imageUrl: root.imageUrl
      crop: true
    }
  }
}
