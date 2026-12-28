pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtMultimedia
import Quickshell
import Quickshell.Io
import qs.Commons as Commons
import qs.Ui

Window {
  id: editor
  required property PluginStrings strings
  required property string script
  property string key: ""
  property int startMs: 0
  property int endMs: 0
  readonly property int total: Math.max(1, player.duration)
  property int fadeMs: 0
  readonly property int lengthMs: endMs - startMs
  readonly property bool tooShort: lengthMs < 3 * fadeMs
  signal saveCut(string key, int start, int end, int fade)
  title: strings.t("trimVideo")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(780 * editor.strings.uiScale), Screen.width - 40)
  height: Math.min(Math.round(660 * editor.strings.uiScale), Screen.height - 70)
  minimumWidth: 420
  minimumHeight: 340

  function stamp(ms) {
    return Math.floor(ms / 60000) + ":" + String(Math.floor(ms / 1000) % 60).padStart(2, "0") + "." + String(Math.floor(ms % 1000 / 10)).padStart(2, "0")
  }
  function open(item) {
    key = item.workshopId
    startMs = endMs = fadeMs = 0
    strip.source = ""
    player.source = item.recordingUrl
    show()
    requestActivate()
    player.play()
    if (!thumbs.running) {
      thumbs.command = [Quickshell.env("LWM_PYTHON") || "python", script, "trim-strip", key]
      thumbs.running = true
    }
  }
  onVisibleChanged: if (!visible) { player.stop(); player.source = ""; strip.source = "" }
  Shortcut { sequence: "Escape"; onActivated: editor.hide() }
  Process {
    id: thumbs
    stdout: StdioCollector { id: jpeg }
    onExited: code => {
      if (!code && editor.visible && command[3] === editor.key) strip.source = jpeg.text.trim()
    }
  }
  MediaPlayer {
    id: player
    videoOutput: preview
    onDurationChanged: if (player.duration > 0) editor.endMs = player.duration
    onPositionChanged: {
      if (player.playing && editor.endMs > 0 && player.position >= editor.endMs && editor.endMs < player.duration)
        player.position = editor.startMs
    }
    onMediaStatusChanged: if (player.mediaStatus === MediaPlayer.EndOfMedia && editor.visible) {
      position = editor.startMs
      play()
    }
  }
  component Caption: Text {
    readonly property var typeScale: Commons.Style.font
    readonly property var popupColors: Commons.Color.popups
    color: popupColors.text
    font.family: typeScale.family
    font.pixelSize: typeScale.body
  }
  ScaledColumn {
    factor: editor.strings.uiScale
    inset: 16
    spacing: 10
    Rectangle {
      color: "black"
      Layout.fillWidth: true
      Layout.fillHeight: true
      VideoOutput { id: preview; anchors.fill: parent }
    }
    RowLayout {
      Layout.fillWidth: true
      Button {
        text: player.playing ? "Ⅱ" : "▶"
        enabled: editor.endMs > 0
        onClicked: {
          if (player.playing) player.pause()
          else { player.position = editor.startMs; player.play() }
        }
      }
      Item {
        id: track
        Layout.fillWidth: true
        Layout.preferredHeight: 58
        Layout.leftMargin: 10
        Layout.rightMargin: 10
        readonly property real leftEdge: width * editor.startMs / editor.total
        readonly property real rightEdge: width * editor.endMs / editor.total
        Image { id: strip; anchors.fill: parent; cache: false }
        Rectangle { anchors.fill: parent; color: "#99000000"; visible: !strip.source.toString() }
        Rectangle { width: track.leftEdge; height: parent.height; color: "#bb000000" }
        Rectangle { x: track.rightEdge; width: parent.width - x; height: parent.height; color: "#bb000000" }
        Rectangle {
          x: track.leftEdge
          width: track.rightEdge - x
          height: parent.height
          color: "transparent"
          border.color: Commons.Color.accent
          border.width: 2
        }
        Rectangle { x: track.width * player.position / editor.total; width: 2; height: parent.height; color: "white" }
        MouseArea {
          anchors.fill: parent
          onPressed: mouse => { player.pause(); player.position = Math.round(mouse.x / width * editor.total) }
          onPositionChanged: mouse => { if (pressed) player.position = Math.round(Math.max(0, Math.min(1, mouse.x / width)) * editor.total) }
        }
        Repeater {
          model: 2
          delegate: Rectangle {
            id: grip
            required property int index
            x: index ? track.rightEdge : track.leftEdge - width
            width: 14
            height: track.height
            color: Commons.Color.accent
            radius: 3
            Rectangle { anchors.centerIn: parent; width: 2; height: 18; color: Commons.Color.background }
            MouseArea {
              anchors.fill: parent
              cursorShape: Qt.SizeHorCursor
              property real offset
              onPressed: mouse => { player.pause(); offset = mouse.x }
              onPositionChanged: mouse => {
                if (!pressed || editor.total < 250) return
                const edge = (grip.index ? track.rightEdge : track.leftEdge) + mouse.x - offset
                const ms = Math.round(edge / track.width * editor.total)
                if (grip.index) {
                  editor.endMs = Math.max(editor.startMs + 250, Math.min(editor.total, ms))
                  player.position = editor.endMs - 1
                } else {
                  editor.startMs = Math.max(0, Math.min(editor.endMs - 250, ms))
                  player.position = editor.startMs
                }
              }
            }
          }
        }
      }
    }
    Caption {
      Layout.alignment: Qt.AlignHCenter
      text: editor.stamp(editor.startMs) + "  —  " + editor.stamp(editor.endMs) + "    (" + editor.stamp(editor.endMs - editor.startMs) + ")"
    }
    RowLayout {
      Layout.fillWidth: true
      Caption { text: editor.strings.t("loopTransition") }
      Dropdown {
        Layout.preferredWidth: Commons.Style.space(145)
        showLabel: false
        value: String(editor.fadeMs)
        options: [0, 250, 500, 1000].map(ms => ({
          value: String(ms), label: ms ? editor.strings.t("loopMs").arg(Commons.I18n.formatNumber(ms)) : editor.strings.t("loopOff")
        }))
        onChanged: value => editor.fadeMs = Number(value)
      }
      Item { Layout.fillWidth: true }
      Caption {
        visible: editor.fadeMs > 0 && !editor.tooShort
        text: editor.strings.t("loopDuration").arg(editor.stamp(Math.max(0, editor.lengthMs - editor.fadeMs)))
      }
    }
    Caption {
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      text: player.error ? editor.strings.t("trimFailed")
        : editor.tooShort ? editor.strings.t("loopShort").arg(editor.stamp(3 * editor.fadeMs))
        : editor.strings.t(editor.fadeMs ? "loopHint" : "trimHint")
    }
    RowLayout {
      Layout.alignment: Qt.AlignRight
      Button { text: editor.strings.t("close"); onClicked: editor.hide() }
      Button {
        text: editor.strings.t("saveCut")
        bordered: true
        enabled: !player.error && !editor.tooShort && editor.lengthMs >= 250
          && (editor.fadeMs > 0 || editor.startMs > 0 || editor.endMs < editor.total)
        onClicked: { editor.saveCut(editor.key, editor.startMs, editor.endMs, editor.fadeMs); editor.hide() }
      }
    }
  }
}
