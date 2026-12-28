pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import qs.Commons as Commons
import qs.Ui

Window {
  id: dialog
  component Label: Text {
    textFormat: Text.PlainText
    readonly property var typeScale: Commons.Style.font
    readonly property var popupColors: Commons.Color.popups
    color: popupColors.text
    font.family: typeScale.family
    font.pixelSize: typeScale.body
  }
  required property PluginStrings strings
  property var scene: ({})
  property string resolution: "720"
  property string rate: "24"
  property string duration: "10"
  property string quality: "medium"
  signal chosen(string action, string key)
  title: strings.t("optimize")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(Commons.Style.space(550) * dialog.strings.uiScale), Screen.width - 30)
  height: Math.min(Math.round((body.implicitHeight + Commons.Style.space(36)) * dialog.strings.uiScale), Screen.height - 70)
  function open(item) {
    scene = item
    show()
    requestActivate()
  }
  Shortcut { sequence: "Escape"; onActivated: dialog.hide() }
  Flickable {
    readonly property real inset: Commons.Style.space(18)
    scale: dialog.strings.uiScale
    transformOrigin: Item.TopLeft
    x: inset * scale
    y: x
    width: parent.width / scale - 2 * inset
    height: parent.height / scale - 2 * inset
    clip: true
    contentHeight: body.implicitHeight
    boundsBehavior: Flickable.StopAtBounds
    ColumnLayout {
      id: body
      width: parent.width
      spacing: Commons.Style.space(10)
      Label { text: dialog.scene.title || ""; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
      Button {
        text: dialog.strings.t("extractClip")
        bordered: true
        enabled: !!dialog.scene.canExtract
        opacity: enabled ? 1 : 0.45
        onClicked: { dialog.hide(); dialog.chosen("optimize", dialog.scene.workshopId) }
      }
      Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: dialog.strings.t(!dialog.scene.hasEncoder ? "needEncoder" : dialog.scene.canExtract ? "optimizeHelp" : "noEmbeddedVideo")
      }
      Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Commons.Color.foreground; opacity: 0.2 }
      ColumnLayout {
        Layout.fillWidth: true
        enabled: !!dialog.scene.canRecord
        opacity: enabled ? 1 : 0.45
        Repeater {
          model: [
            ["resolution", "recordSize", ["720", "1080", "1440"], "p"],
            ["rate", "FPS", ["24", "30", "60"], ""],
            ["duration", "recordTime", ["10", "15", "30", "60"], ""],
            ["quality", "quality", ["low", "medium", "high"], ""]
          ]
          delegate: RowLayout {
            id: row
            required property var modelData
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; text: row.modelData[1] === "FPS" ? "FPS" : dialog.strings.t(row.modelData[1]) }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(180)
              showLabel: false
              value: dialog[row.modelData[0]]
              options: row.modelData[2].map(v => ({value: v, label: row.modelData[0] === "quality" ? dialog.strings.t("encode_" + v) : v + row.modelData[3]}))
              onChanged: v => dialog[row.modelData[0]] = v
            }
          }
        }
      }
      Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: dialog.strings.t(!dialog.scene.hasEncoder ? "needEncoder" : !dialog.scene.hasPackage ? "needPackage" : dialog.scene.canRecord ? "recordHelp" : "needRecorder")
      }
      RowLayout {
        Layout.alignment: Qt.AlignRight
        Button { text: dialog.strings.t("cancel"); onClicked: dialog.hide() }
        Button {
          text: dialog.strings.t("recordLabel")
          enabled: !!dialog.scene.canRecord
          opacity: enabled ? 1 : 0.45
          bordered: true
          onClicked: { dialog.hide(); dialog.chosen("record-scene", dialog.scene.workshopId) }
        }
      }
    }
  }
}
