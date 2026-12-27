pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

Item {
  id: root
  required property string address
  property bool animate: false
  property bool inView: false
  property string cached: ""
  property bool failed: false
  readonly property string script: decodeURIComponent(String(Qt.resolvedUrl("../../plugin.py")).replace(/^file:\/\//, ""))
  readonly property bool ready: image.status === Image.Ready || fallback.status === Image.Ready
  readonly property url fullSource: image.frameCount > 1 ? cached : address.replace("imw=480", "imw=1920")

  onAddressChanged: {
    cached = ""
    failed = false
  }

  Timer {
    interval: 100
    running: root.inView && !!root.address && !root.cached && !root.failed && !fetch.running
    onTriggered: {
      fetch.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "thumbnail", root.address]
      fetch.running = true
    }
  }

  Process {
    id: fetch
    stdout: StdioCollector { id: result }
    onExited: function(code) {
      if (command[command.length - 1] !== root.address) return
      if (code === 0 && result.text.trim().startsWith("file://")) root.cached = result.text.trim()
      else root.failed = true
    }
  }

  AnimatedImage {
    id: image
    objectName: "onlineThumbnail"
    anchors.fill: parent
    source: root.cached
    asynchronous: true
    cache: false
    paused: !root.animate || !root.inView
    sourceSize.width: 480
    fillMode: Image.PreserveAspectCrop
    onStatusChanged: if (status === Image.Error) root.failed = true
  }

  Image {
    id: fallback
    anchors.fill: parent
    asynchronous: true
    fillMode: Image.PreserveAspectCrop
    source: root.failed ? root.address.replace("https://images.steamusercontent.com/", "https://steamuserimages-a.akamaihd.net/") : ""
  }
}
