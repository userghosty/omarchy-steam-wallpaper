pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io
import qs.Commons as Commons
import qs.Ui

Window {
  id: root
  required property PluginStrings strings
  required property string script
  property var result: ({})
  property var previous: ({})
  property string videoId: ""
  property var videoRows: []
  readonly property bool hasVideo: videoRows.length > 0
  readonly property bool switching: comparison.running || tuner.running
  signal videoSelected(string key)
  property bool canRecord: false
  property string failure: ""
  readonly property bool comparing: !!result.item && result.item === previous.item && !!previous.rows
  signal recordRequested()
  property int elapsed: 0
  readonly property var typeScale: Commons.Style.font
  title: strings.t("benchTitle")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(Commons.Style.space(780) * root.strings.uiScale), Screen.width - 32)
  height: Math.min(Math.round(Commons.Style.space(550) * root.strings.uiScale), Screen.height - 60)

  function open() {
    if (worker.running || switching) return
    previous = ({})
    measure()
  }

  function mode(config) {
    return config.fps ? strings.t("benchMode").arg(config.fps).arg(strings.t("quality_" + config.quality))
                      : strings.t("benchOriginal")
  }

  function tune(undo) {
    failure = ""
    tuner.command = [Quickshell.env("LWM_PYTHON") || "python", script, "benchmark-tune", result.stamp].concat(
      undo ? ["undo"] : [String(result.proposal.fps), result.proposal.quality])
    tuner.running = true
  }

  function measure() {
    failure = ""
    videoRows = []
    videoId = ""
    result = ({})
    elapsed = 0
    show()
    requestActivate()
    worker.running = true
  }

  Process {
    id: tuner
    onExited: function(code) {
      if (!root.visible) return
      if (code !== 0) {
        root.failure = code === 10 ? "rendererOptionsUnsupported" : "benchError"
        return
      }
      root.previous = root.result
      root.measure()
    }
  }

  function compare() {
    failure = ""
    videoRows = []
    comparison.command = [Quickshell.env("LWM_PYTHON") || "python", script, "benchmark-compare", result.stamp, videoId]
    comparison.running = true
  }

  Process {
    id: comparison
    stdout: StdioCollector { id: videoOutput }
    onExited: function(code) {
      if (!root.visible) return
      try {
        const data = code === 0 ? JSON.parse(videoOutput.text) : {}
        if (data.rows) root.videoRows = data.rows
        else root.failure = data.error || "benchCompareError"
      } catch (e) {
        root.failure = "benchCompareError"
      }
    }
  }

  onVisibleChanged: {
    if (!visible && worker.running) worker.signal(15)
    if (!visible && comparison.running) comparison.signal(15)
  }
  Shortcut { sequence: "Escape"; onActivated: root.hide() }
  Timer {
    running: worker.running
    repeat: true
    interval: 1000
    onTriggered: root.elapsed = Math.min(15, root.elapsed + 1)
  }
  Process {
    id: worker
    command: [Quickshell.env("LWM_PYTHON") || "python", root.script, "benchmark"]
    stdout: StdioCollector { id: output }
    onExited: function(code) {
      if (!root.visible) return
      try {
        root.result = code === 0 ? JSON.parse(output.text) : { error: "benchFailed" }
        if (root.result.versions?.length) root.videoId = root.result.versions[0].value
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
    Layout.preferredWidth: Commons.Style.space(root.hasVideo ? 115 : 135)
    horizontalAlignment: Text.AlignRight
  }
  ScaledColumn {
    factor: root.strings.uiScale
    inset: Commons.Style.space(20)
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
          Cell { visible: root.hasVideo || root.comparing; text: root.strings.t(root.hasVideo ? "benchSceneAvg" : "benchBefore"); opacity: 0.85 }
          Cell { text: root.strings.t(root.hasVideo ? "benchVideoAvg" : root.comparing ? "benchAfter" : "benchAvg"); opacity: 0.85 }
          Cell { visible: root.hasVideo; text: root.strings.t("benchScenePeak"); opacity: 0.85 }
          Cell { text: root.strings.t(root.hasVideo ? "benchVideoPeak" : "benchPeak"); opacity: 0.85 }
        }
        Repeater {
          model: root.hasVideo ? root.videoRows : root.result.rows || []
          delegate: RowLayout {
            id: row
            required property var modelData
            readonly property var prior: root.hasVideo || root.comparing ? (root.hasVideo ? root.result : root.previous).rows.find(
              r => r.device === modelData.device && r.label === modelData.label) : null
            function format(value) {
              return value == null ? "—" : Commons.I18n.formatNumber(value, Number.isInteger(value) ? 0 : 1) + " " + modelData.unit
            }
            Copy {
              Layout.fillWidth: true
              text: (row.modelData.device ? root.strings.t("deviceUsage") + " · " + row.modelData.device
                : root.strings.t("benchWallpaper")) + " · " + row.modelData.label
            }
            Cell { visible: root.hasVideo || root.comparing; text: row.format(row.prior ? row.prior.avg : null) }
            Cell { text: row.format(row.modelData.avg) }
            Cell { visible: root.hasVideo; text: row.format(row.prior ? row.prior.peak : null) }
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
    Copy {
      visible: !!root.result.current
      Layout.fillWidth: true
      text: visible ? root.strings.t("benchCurrent").arg(root.mode(root.result.current)) : ""
    }
    Copy {
      Layout.fillWidth: true
      visible: tuner.running || !!root.failure || !!root.result.advice
      text: tuner.running ? root.strings.t("benchBusy")
        : root.failure ? root.strings.t(root.failure)
        : root.result.proposal ? root.strings.t("benchTry").arg(root.mode(root.result.proposal)).arg(root.mode(root.result.current))
        : root.result.advice ? root.strings.t(root.result.advice) : ""
    }
    Copy {
      Layout.fillWidth: true
      visible: !!root.videoId && !root.failure
      text: root.strings.t(comparison.running ? "benchComparing" : root.hasVideo ? "benchCompared" : "benchCompareHint")
    }
    RowLayout {
      visible: !!root.videoId
      enabled: !root.switching
      Dropdown {
        Layout.fillWidth: true
        showLabel: false
        value: root.videoId
        options: root.result.versions || []
        onChanged: value => { root.videoRows = []; root.videoId = value }
      }
      Button {
        text: root.strings.t("benchCompare")
        bordered: true
        onClicked: root.compare()
      }
      Button {
        visible: root.hasVideo
        text: root.strings.t("benchUseVideo")
        onClicked: { root.hide(); root.videoSelected(root.videoId) }
      }
    }
    RowLayout {
      enabled: !tuner.running
      Button {
        visible: !comparison.running && !!root.result.proposal && !root.failure
        bordered: true
        text: root.strings.t("benchAction")
        onClicked: root.tune(false)
      }
      Button {
        visible: !comparison.running && !!root.result.undo
        text: root.strings.t("benchUndo")
        onClicked: root.tune(true)
      }
      Button {
        visible: !comparison.running && !!root.result.record && root.canRecord
        text: root.strings.t("benchRecord")
        onClicked: { root.hide(); root.recordRequested() }
      }
      Item { Layout.fillWidth: true }
      Button {
        visible: !worker.running && !comparison.running
        bordered: true
        text: root.strings.t("benchAgain")
        onClicked: root.open()
      }
      Button {
        text: root.strings.t(worker.running || comparison.running ? "cancel" : "close")
        onClicked: root.hide()
      }
    }
  }
}
