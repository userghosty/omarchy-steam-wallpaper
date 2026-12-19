pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import Quickshell.Io
import qs.Commons as Commons
import qs.Ui

Window {
  id: root
  required property PluginStrings strings
  required property string script
  property var result: ({})
  property int elapsed: 0
  readonly property var typeScale: Commons.Style.font
  title: strings.t("benchTitle")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Commons.Style.space(680), Screen.width - 32)
  height: Math.min(Commons.Style.space(360), Screen.height - 60)

  function open() {
    if (worker.running) return
    result = ({})
    elapsed = 0
    show()
    requestActivate()
    worker.running = true
  }

  onVisibleChanged: if (!visible && worker.running) worker.signal(15)
  Shortcut { sequence: "Escape"; onActivated: root.hide() }
  Timer {
    running: worker.running
    repeat: true
    interval: 1000
    onTriggered: root.elapsed = Math.min(15, root.elapsed + 1)
  }
  Process {
    id: worker
    command: ["python", root.script, "benchmark"]
    stdout: StdioCollector { id: output }
    onExited: function(code) {
      if (!root.visible) return
      try {
        root.result = code === 0 ? JSON.parse(output.text) : { error: "benchFailed" }
      } catch (e) {
        root.result = { error: "benchFailed" }
      }
    }
  }

  component Copy: Text {
    textFormat: Text.PlainText
    color: Commons.Color.foreground
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
    wrapMode: Text.Wrap
  }
  component Cell: Copy {
    Layout.preferredWidth: Commons.Style.space(120)
    horizontalAlignment: Text.AlignRight
  }
  ColumnLayout {
    anchors.fill: parent
    anchors.margins: Commons.Style.space(20)
    spacing: Commons.Style.space(12)
    Copy {
      Layout.fillWidth: true
      font.bold: true
      text: worker.running ? root.strings.t("benchRunning").arg(root.elapsed)
        : root.result.error ? root.strings.t(root.result.error) : root.title
    }
    Controls.ProgressBar {
      Layout.fillWidth: true
      visible: worker.running
      value: root.elapsed / 15
    }
    Copy {
      Layout.fillWidth: true
      visible: !!root.result.overlap
      text: root.strings.t("rendererOverlap")
    }
    Controls.ScrollView {
      id: scroll
      Layout.fillWidth: true
      Layout.fillHeight: true
      clip: true
      contentWidth: availableWidth
      ColumnLayout {
        width: scroll.availableWidth
        spacing: Commons.Style.space(10)
        RowLayout {
          visible: !!root.result.rows
          Item { Layout.fillWidth: true }
          Cell { text: root.strings.t("benchAvg"); opacity: 0.85 }
          Cell { text: root.strings.t("benchPeak"); opacity: 0.85 }
        }
        Repeater {
          model: root.result.rows || []
          delegate: RowLayout {
            id: row
            required property var modelData
            function format(value) {
              return value == null ? "—" : value + " " + modelData.unit
            }
            Copy {
              Layout.fillWidth: true
              text: (row.modelData.device ? root.strings.t("deviceUsage") + " · " + row.modelData.device
                : root.strings.t("benchWallpaper")) + " · " + row.modelData.label
            }
            Cell { text: row.format(row.modelData.avg) }
            Cell { text: row.format(row.modelData.peak) }
          }
        }
      }
    }
    Copy {
      Layout.fillWidth: true
      opacity: 0.85
      text: root.strings.t("benchHint")
    }
    RowLayout {
      Item { Layout.fillWidth: true }
      Button {
        visible: !worker.running
        bordered: true
        text: root.strings.t("benchAgain")
        onClicked: root.open()
      }
      Button {
        text: root.strings.t(worker.running ? "cancel" : "close")
        onClicked: root.hide()
      }
    }
  }
}
