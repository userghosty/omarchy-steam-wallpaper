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
  readonly property var typeScale: Commons.Style.font
  readonly property var themePalette: Commons.Color.popups
  signal saved()

  component Label: Text {
    textFormat: Text.PlainText
    color: root.themePalette.text
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
  }

  title: root.strings.t("renameWallpaper")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(Commons.Style.space(480) * root.strings.uiScale), Screen.width - 40)
  height: Math.round((renameBody.implicitHeight + 36) * root.strings.uiScale)
  property string key: ""
  property string original: ""
  property bool renamed: false
  property bool failed: false

  function open(item) {
    key = item.workshopId
    original = item.originalTitle || item.title
    renamed = !!item.originalTitle
    failed = false
    nameField.text = item.title
    show()
    requestActivate()
    nameField.forceActiveFocus()
    nameField.selectAll()
  }

  function save(value) {
    if (renameProc.running) return
    renameProc.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "rename", key, value === original ? "" : value]
    renameProc.running = true
  }

  Process {
    id: renameProc
    onExited: code => {
      root.failed = code !== 0
      if (!code) {
        root.hide()
        root.saved()
      }
    }
  }

  Shortcut { sequence: "Escape"; onActivated: root.hide() }
  ScaledColumn {
    id: renameBody
    factor: root.strings.uiScale
    inset: 18
    fitContent: true
    spacing: 12
    Label { text: root.title; font.bold: true }
    Controls.TextField {
      id: nameField
      Layout.fillWidth: true
      maximumLength: 120
      selectByMouse: true
      color: root.themePalette.text
      font.family: root.typeScale.family
      font.pixelSize: root.typeScale.body
      padding: 9
      background: Rectangle { color: Commons.Color.background; border.color: Commons.Color.accent }
      onAccepted: if (text.trim()) root.save(text.trim())
    }
    Label {
      Layout.fillWidth: true
      visible: root.failed || root.renamed
      text: root.failed ? root.strings.t("renameFailed") : root.original
      elide: Text.ElideRight
    }
    RowLayout {
      Layout.fillWidth: true
      Button {
        visible: root.renamed
        text: root.strings.t("resetName")
        onClicked: root.save("")
      }
      Item { Layout.fillWidth: true }
      Button { text: root.strings.t("cancel"); onClicked: root.hide() }
      Button {
        text: root.strings.t("save")
        bordered: true
        enabled: !renameProc.running && nameField.text.trim().length > 0
        onClicked: root.save(nameField.text.trim())
      }
    }
  }
}
