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
  property var wallpapers: []
  readonly property var choices: wallpapers.filter(w => /^[0-9]{1,20}$/.test(w.workshopId) && !w.missing
    && ["scene","video"].includes(w.kind)).map(w => ({value:w.workshopId,label:w.title}))
  property var monitors: []
  property var layout: ({})
  property bool failed: false
  property bool layoutActive: false
  signal applyRequested(var layout)
  title: strings.t("monitorLayout")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(620 * root.strings.uiScale), Screen.width - 40)
  height: Math.min(Math.round(440 * root.strings.uiScale), Screen.height - 60)

  function open() {
    if (reader.running) return
    failed = false
    monitors = []
    reader.running = true
    show()
    requestActivate()
  }

  function change(name, id) {
    const next = Object.assign({}, layout)
    if (id) next[name] = id
    else delete next[name]
    layout = next
  }

  Process {
    id: reader
    command: [Quickshell.env("LWM_PYTHON") || "python", root.script, "monitor-layout"]
    stdout: StdioCollector { id: output }
    onExited: code => {
      try {
        if (code) throw new Error("Monitor query failed")
        const data = JSON.parse(output.text)
        root.layout = data.layout
        root.monitors = data.monitors
      } catch (e) { root.failed = true }
    }
  }
  Shortcut { sequence: "Escape"; onActivated: root.hide() }
  ScaledColumn {
    factor: root.strings.uiScale
    inset: 18
    spacing: 12
    Text {
      Layout.fillWidth: true
      color: Commons.Color.foreground
      wrapMode: Text.Wrap
      text: root.strings.t(root.failed ? "monitorLayoutFailed" : "monitorLayoutHint")
    }
    ListView {
      id: list
      Layout.fillWidth: true
      Layout.fillHeight: true
      model: root.monitors
      clip: true
      spacing: 10
      delegate: RowLayout {
        id: row
        required property string modelData
        width: list.width
        Text {
          Layout.fillWidth: true
          color: Commons.Color.foreground
          text: row.modelData
        }
        Controls.ComboBox {
          Layout.preferredWidth: 350
          Layout.maximumWidth: list.width * 0.7
          model: [{value:"",label:root.strings.t("monitorFallback")}].concat(root.choices)
          textRole: "label"
          valueRole: "value"
          currentIndex: Math.max(0,indexOfValue(root.layout[row.modelData] || ""))
          onActivated: root.change(row.modelData, currentValue)
        }
      }
    }
    Text {
      Layout.fillWidth: true
      visible: root.layoutActive
      color: Commons.Color.accent
      wrapMode: Text.Wrap
      text: root.strings.t("monitorLayoutActive")
    }
    RowLayout {
      Item { Layout.fillWidth: true }
      Button { text: root.strings.t("cancel"); onClicked: root.hide() }
      Button {
        text: root.strings.t("apply")
        bordered: true
        enabled: !reader.running && !root.failed && root.monitors.some(name => root.choices.some(w => w.value === root.layout[name]))
        onClicked: {
          root.applyRequested(root.layout)
          root.hide()
        }
      }
    }
  }
}
