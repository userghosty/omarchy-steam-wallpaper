pragma ComponentBehavior: Bound

import QtQuick
import QtMultimedia
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  id: root
  readonly property url source: Quickshell.env("LWM_SOURCE")
  readonly property bool still: Quickshell.env("LWM_STILL") === "1"
  property bool paused: false
  property int readyCount: 0

  Process {
    id: notify
    command: ["systemd-notify", "--ready"]
    running: root.readyCount > 0 && root.readyCount === Quickshell.screens.length
  }

  IpcHandler {
    target: "video"
    function pause(value: bool): void { root.paused = value }
  }

  Variants {
    model: Quickshell.screens
    PanelWindow {
      id: surface
      required property var modelData
      screen: modelData
      anchors { left: true; right: true; top: true; bottom: true }
      exclusionMode: ExclusionMode.Ignore
      mask: Region {}
      WlrLayershell.layer: WlrLayer.Bottom
      WlrLayershell.namespace: "linux-live-wallpaper"
      property bool ready: false
      onReadyChanged: if (ready) root.readyCount++
      Component.onDestruction: if (ready) root.readyCount--

      Image {
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        source: root.still ? root.source : ""
        onStatusChanged: {
          if (status === Image.Ready) surface.ready = true
          if (status === Image.Error) Qt.quit()
        }
      }
      Loader {
        anchors.fill: parent
        active: !root.still
        sourceComponent: Item {
          VideoOutput {
            id: output
            anchors.fill: parent
            fillMode: VideoOutput.PreserveAspectCrop
            Connections {
              target: output.videoSink
              function onVideoFrameChanged() {
                if (surface.ready) return
                surface.ready = true
                if (root.paused) player.pause()
              }
            }
          }
          MediaPlayer {
            id: player
            source: root.source
            loops: MediaPlayer.Infinite
            videoOutput: output
            Component.onCompleted: play()
            onErrorOccurred: Qt.quit()
          }
          Connections {
            target: root
            function onPausedChanged() {
              root.paused ? player.pause() : player.play()
            }
          }
        }
      }
    }
  }
}
