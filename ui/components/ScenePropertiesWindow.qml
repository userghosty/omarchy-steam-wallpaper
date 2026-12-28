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
  property string key: ""
  property var rows: []
  property var values: ({})
  property bool failed: false
  title: strings.t("sceneProperties")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(680 * root.strings.uiScale), Screen.width - 40)
  height: Math.min(Math.round(620 * root.strings.uiScale), Screen.height - 60)

  function open(itemId) {
    if (reader.running || writer.running) return
    key = itemId
    rows = []
    values = ({})
    failed = false
    reader.running = true
    show()
    requestActivate()
  }

  function change(key, value) {
    const next = Object.assign({}, values)
    next[key] = value
    values = next
  }

  function save(reset) {
    if (writer.running) return
    writer.command = [Quickshell.env("LWM_PYTHON") || "python", script, "scene-properties", key, JSON.stringify(reset ? {} : values)]
    writer.running = true
  }

  Process {
    id: reader
    command: [Quickshell.env("LWM_PYTHON") || "python", root.script, "scene-properties", root.key]
    stdout: StdioCollector { id: output }
    onExited: code => {
      try {
        if (code !== 0) throw new Error("Properties unavailable")
        const data = JSON.parse(output.text)
        root.rows = data.rows
        root.values = data.values
      } catch (e) { root.failed = true }
    }
  }
  Process {
    id: writer
    onExited: code => {
      root.failed = code !== 0
      if (!code) root.hide()
    }
  }
  Shortcut { sequence: "Escape"; onActivated: root.hide() }

  ScaledColumn {
    factor: root.strings.uiScale
    inset: 18
    spacing: 12
    Text {
      Layout.fillWidth: true
      text: root.strings.t(root.failed ? "scenePropertiesFailed" : reader.running ? "scenePropertiesLoading" : root.rows.length ? "scenePropertiesHint" : "scenePropertiesEmpty")
      color: Commons.Color.foreground
      wrapMode: Text.Wrap
    }
    ListView {
      id: list
      Layout.fillWidth: true
      Layout.fillHeight: true
      clip: true
      spacing: 8
      model: root.rows
      delegate: RowLayout {
        id: row
        required property var modelData
        width: list.width
        readonly property string selected: root.values[modelData.key] ?? modelData.value
        Text {
          Layout.fillWidth: true
          text: row.modelData.label
          textFormat: Text.PlainText
          color: Commons.Color.foreground
          wrapMode: Text.Wrap
        }
        Controls.ComboBox {
          visible: ["boolean","combo"].includes(row.modelData.kind)
          Layout.preferredWidth: 200
          textRole: "label"
          valueRole: "value"
          readonly property var choices: row.modelData.kind === "boolean"
            ? [{value:"0",label:root.strings.t("option_disabled")},{value:"1",label:root.strings.t("option_enabled")}]
            : row.modelData.choices
          model: choices
          currentIndex: choices.findIndex(choice => choice.value === row.selected)
          onActivated: root.change(row.modelData.key, choices[currentIndex].value)
        }
        Controls.TextField {
          visible: ["slider","color"].includes(row.modelData.kind)
          Layout.preferredWidth: 200
          text: row.selected
          onTextEdited: root.change(row.modelData.key, text)
        }
        Text {
          visible: row.modelData.kind === "slider"
          text: (row.modelData.min || "") + "–" + (row.modelData.max || "")
          color: Commons.Color.foreground
        }
      }
    }
    RowLayout {
      Button {
        enabled: !reader.running && !writer.running
        text: root.strings.t("scenePropertiesReset")
        onClicked: root.save(true)
      }
      Item { Layout.fillWidth: true }
      Button { text: root.strings.t("cancel"); onClicked: root.hide() }
      Button {
        bordered: true
        enabled: !reader.running && !writer.running && root.rows.length > 0
        text: root.strings.t("save")
        onClicked: root.save(false)
      }
    }
  }
}
