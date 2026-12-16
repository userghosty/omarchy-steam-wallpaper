pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import qs.Commons as Commons
import qs.Ui

Window {
  id: root
  title: strings.t("settings") + " · Steam Workshop Wallpaper"
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Commons.Style.space(650), Screen.width - 40)
  height: Math.min(Commons.Style.space(640), Screen.height - 80)
  minimumWidth: width
  maximumWidth: width
  minimumHeight: height
  maximumHeight: height

  readonly property var typeScale: Commons.Style.font
  readonly property var themePalette: Commons.Color.popups
  property string fps: "30"
  property string quality: "full"
  property var draft: ({})
  property string cacheSize: ""
  property int cacheFiles: 0
  property bool cacheActive: false
  property bool canClear: false
  property string cacheStatus: ""
  signal saved(string fps, string quality, var options)
  signal clearRequested()

  function open(savedFps, savedQuality, options) {
    fps = savedFps
    quality = savedQuality
    draft = Object.assign({}, options)
    show()
    requestActivate()
  }

  function save() {
    saved(fps, quality, draft)
    hide()
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("../../i18n") }
  Shortcut { sequence: "Escape"; onActivated: root.hide() }

  ColumnLayout {
    anchors.fill: parent
    anchors.margins: Commons.Style.space(20)
    spacing: Commons.Style.space(12)

    Heading { text: strings.t("settings") }
    Controls.ScrollView {
      id: scroll
      Layout.fillWidth: true
      Layout.fillHeight: true
      contentWidth: availableWidth
      clip: true
      ColumnLayout {
        width: scroll.availableWidth - Commons.Style.space(12)
        spacing: Commons.Style.space(9)
        RowLayout {
          Label { text: "FPS" }
          Dropdown {
            Layout.preferredWidth: Commons.Style.space(100)
            showLabel: false
            value: root.fps
            options: ["15", "30", "60", "120"]
            onChanged: v => root.fps = v
          }
          Item { Layout.fillWidth: true }
          Label { text: strings.t("quality") }
          Dropdown {
            Layout.preferredWidth: Commons.Style.space(180)
            showLabel: false
            value: root.quality
            options: ["full", "half", "quarter"].map(v => ({ value: v, label: strings.t("quality_" + v) }))
            onChanged: v => root.quality = v
          }
        }
        Hint { text: strings.t("settingsApplyHint") }
        Heading { text: strings.t("advancedSettings") }
        Repeater {
          model: [
            {key:"fullscreen", values:["pause", "continue"]},
            {key:"battery", values:["continue", "pause"]},
            {key:"post", values:["default", "disabled", "enabled", "ultra"]},
            {key:"shadows", values:["default", "disabled", "low", "medium", "high", "ultra"]},
            {key:"volumetrics", values:["default", "disabled", "low", "medium", "high", "ultra"]},
            {key:"msaa", values:["default", "none", "x2", "x4", "x8"]}
          ]
          delegate: RowLayout {
            id: optionRow
            required property var modelData
            Layout.fillWidth: true
            Label { text: strings.t("setting_" + optionRow.modelData.key); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.draft[optionRow.modelData.key] || "default"
              options: optionRow.modelData.values.map(v => ({value:v, label:strings.t("option_" + v)}))
              onChanged: function(v) {
                const next = Object.assign({}, root.draft)
                next[optionRow.modelData.key] = v
                root.draft = next
              }
            }
          }
        }
        Hint { text: strings.t("optionsApplyHint") }
        Heading { text: strings.t("videoCache") }
        RowLayout {
          Label {
            Layout.fillWidth: true
            text: root.cacheSize + " · " + strings.t("cacheFiles").arg(root.cacheFiles)
          }
          Button {
            text: strings.t("clearCache")
            enabled: root.canClear
            bordered: true
            onClicked: root.clearRequested()
          }
        }
        Hint { text: root.cacheStatus || strings.t(root.cacheActive ? "cacheActiveHint" : "cacheIdleHint") }
      }
    }

    RowLayout {
      Layout.alignment: Qt.AlignRight
      Button { text: strings.t("cancel"); bordered: true; onClicked: root.hide() }
      Button { text: strings.t("save"); bordered: true; foreground: Commons.Color.accent; onClicked: root.save() }
    }
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: root.themePalette.text
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
  }

  component Heading: Label {
    font.bold: true
    font.pixelSize: root.typeScale.title
    color: Commons.Color.accent
  }

  component Hint: Label {
    Layout.fillWidth: true
    color: Commons.Color.muted
    wrapMode: Text.Wrap
  }
}
