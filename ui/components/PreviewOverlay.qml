pragma ComponentBehavior: Bound

import QtQuick

MouseArea {
  id: root
  property url videoUrl
  property url imageUrl
  property bool paused: false
  property bool remote: false
  property string mode: "hover"
  readonly property bool available: visible && enabled && !paused && mode !== "off"
  readonly property bool animateImage: available && ((remote && mode === "always") || motion.ready)
  readonly property bool hovering: containsMouse && available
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
    active: ready && root.hovering && (!root.remote || root.videoUrl.toString() !== "")
    sourceComponent: PreviewMedia {
      videoUrl: root.videoUrl
      imageUrl: root.remote ? "" : root.imageUrl
      crop: true
    }
  }
}
