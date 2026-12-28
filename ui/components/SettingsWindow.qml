pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import qs.Commons as Commons
import qs.Ui

Window {
  id: root
  title: root.strings.t("settings") + " · Steam Workshop Wallpaper"
  modality: Qt.WindowModal
  color: Commons.Color.background
  readonly property int preferredSize: Math.round(Commons.Style.space(700) * strings.uiScale)
  readonly property int preferredWidth: Math.min(preferredSize, Screen.width - 40)
  readonly property int preferredHeight: Math.min(preferredSize, Screen.height - 80)
  width: preferredWidth
  minimumWidth: preferredWidth
  maximumWidth: preferredWidth
  height: preferredHeight
  minimumHeight: preferredHeight
  maximumHeight: preferredHeight

  readonly property var typeScale: Commons.Style.font
  readonly property var themePalette: Commons.Color.popups
  property string languageChoice: "system"
  property string scaleChoice: "100"
  property string previewMode: "always"
  property string mouseScroll: "1"
  property string touchpadScroll: "1"
  PlaybackProfiles { id: profiles }
  property alias fps: profiles.fps
  property alias quality: profiles.quality
  property alias draft: profiles.options
  property var diagnostics: ({})
  property bool checkingTools: false
  signal checkTools()
  property var sceneStorage: ({})
  property bool storageBusy: false
  signal storageRequested(string token)
  property string cacheSize: ""
  property bool busy: false
  property bool overLimit: false
  property int limit: 0
  property int cacheFiles: 0
  property bool cacheActive: false
  property bool canClear: false
  property string confirmToken: ""
  property string cacheStatus: ""
  signal saved(string fps, string quality, var options, int limit, string mode, string language, string mouse, string touchpad, bool configured, var before)
  signal clearRequested()

  function open(savedFps, savedQuality, options, savedLimit, mode, mouse, touchpad, configured, before) {
    confirmToken = ""
    storageRequested("")
    mouseScroll = mouse
    touchpadScroll = touchpad
    scaleChoice = strings.scalePercent
    languageChoice = strings.preference
    previewMode = mode
    limit = savedLimit
    profiles.load(savedFps, savedQuality, options, !!configured, before)
    show()
    requestActivate()
  }

  function save() {
    saved(fps, quality, draft, limit, previewMode, languageChoice, mouseScroll, touchpadScroll, profiles.configured, profiles.before)
    hide()
  }

  required property PluginStrings strings
  Shortcut { sequence: "Escape"; onActivated: root.hide() }

  ScaledColumn {
    factor: root.strings.uiScale
    inset: Commons.Style.space(20)
    spacing: Commons.Style.space(14)

    Heading { text: root.strings.t("settings") }

    Controls.ScrollView {
      id: scroll
      Layout.fillWidth: true
      Layout.fillHeight: true
      contentWidth: availableWidth
      clip: true
      ColumnLayout {
        width: scroll.availableWidth - Commons.Style.space(12)
        spacing: Commons.Style.space(14)

        Section {
          title: root.strings.t("profileTitle")
          GridLayout {
            Layout.fillWidth: true
            columns: width < Commons.Style.space(540) ? 2 : 5
            Button {
              Layout.fillWidth: true
              Layout.preferredWidth: 1
              text: root.strings.t("profileNone")
              selected: !profiles.before
              bordered: true
              onClicked: profiles.disable()
            }
            Repeater {
              model: profiles.presets
              delegate: Button {
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                text: modelData.name
                bordered: true
                selected: profiles.current === modelData.name
                onClicked: profiles.select(modelData)
              }
            }
          }
          Hint {
            color: root.themePalette.text
            text: root.strings.t(!profiles.configured ? "profileOriginal" : "profile" + profiles.current)
          }
          Hint { text: root.strings.t("profilePriority"); color: root.themePalette.text; opacity: 0.85 }
        }

        Section {
          title: root.strings.t("generalSettings")

          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("language"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.languageChoice
              options: [{ value: "system", label: root.strings.t("systemLanguage") },
                        { value: "ru", label: "Русский" }, { value: "en", label: "English" }]
              onChanged: v => root.languageChoice = v
            }
          }
          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("uiScale"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.scaleChoice
              options: ["80", "90", "100", "110", "125"].map(v => ({ value: v, label: v + "%" }))
              onChanged: v => root.scaleChoice = v
            }
          }
          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("previewMode"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.previewMode
              options: ["always", "hover", "off"].map(v => ({ value: v, label: root.strings.t("preview_" + v) }))
              onChanged: v => root.previewMode = v
            }
          }
        }

        Section {
          title: root.strings.t("diagTitle")
          Hint { text: root.strings.t("diagHint"); color: root.themePalette.text }
          Button {
            text: root.strings.t(root.checkingTools ? "diagChecking" : "diagCheck")
            enabled: !root.checkingTools
            bordered: true
            onClicked: root.checkTools()
          }
          Hint {
            visible: !!root.diagnostics.error
            color: Commons.Color.warning
            text: root.diagnostics.error ? root.strings.t(root.diagnostics.error) : ""
          }
          Repeater {
            model: root.diagnostics.widget ? ["widget", "video", "downloads", "scenes", "recording"] : []
            delegate: RowLayout {
              id: toolRow
              required property string modelData
              readonly property var issues: root.diagnostics[modelData] || []
              Layout.fillWidth: true
              Label { text: root.strings.t("diag_" + toolRow.modelData) }
              Hint {
                horizontalAlignment: Text.AlignRight
                color: toolRow.issues.length ? Commons.Color.warning : Commons.Color.accent
                text: toolRow.issues.length ? toolRow.issues.map(name => root.strings.toolName(name)).join(", ")
                  : root.strings.t("diagFound")
              }
            }
          }
        }

        Section {
          title: root.strings.t("scrollSettings")
          Repeater {
            model: ["mouse", "touchpad"]
            delegate: RowLayout {
              id: scrollRow
              required property string modelData
              Layout.fillWidth: true
              Label { text: root.strings.t(scrollRow.modelData === "mouse" ? "scrollMouse" : "scrollTouchpad"); Layout.fillWidth: true }
              Dropdown {
                Layout.preferredWidth: Commons.Style.space(230)
                showLabel: false
                value: scrollRow.modelData === "mouse" ? root.mouseScroll : root.touchpadScroll
                options: ["0.5", "0.75", "1", "1.5", "2", "3"].map(v => ({ value: v, label: Math.round(Number(v) * 100) + "%" }))
                onChanged: v => { if (scrollRow.modelData === "mouse") root.mouseScroll = v; else root.touchpadScroll = v }
              }
            }
          }
        }

        Section {
          title: root.strings.t("playbackSettings")

          RowLayout {
            Layout.fillWidth: true
            Label { text: "FPS"; Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.fps
              options: ["15", "30", "60", "120"]
              onChanged: v => { profiles.configured = true; root.fps = v }
            }
          }
          Hint { text: root.strings.t("fpsHint") }

          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("quality"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.quality
              options: ["full", "half", "quarter"].map(v => ({ value: v, label: root.strings.t("quality_" + v) }))
              onChanged: v => { profiles.configured = true; root.quality = v }
            }
          }
          Hint { text: root.strings.t("qualityHint") }
          Hint { text: root.strings.t("settingsApplyHint") }
        }

        Section {
          title: root.strings.t("fullscreenSettings")

          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("setting_fullscreen"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.draft["fullscreen"] || "default"
              options: ["continue", "pause", "game"].map(v => ({
                value: v,
                label: root.strings.t((v === "game" ? "option_" : "fullscreen_") + v)
              }))
              onChanged: function(v) {
                const next = Object.assign({}, root.draft)
                next.fullscreen = v
                root.draft = next
              }
            }
          }
          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("setting_battery"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: root.draft["battery"] || "continue"
              options: ["continue", "pause"].map(v => ({ value: v, label: root.strings.t("option_" + v) }))
              onChanged: function(v) {
                const next = Object.assign({}, root.draft)
                next.battery = v
                root.draft = next
              }
            }
          }
          Hint { text: root.strings.t("fullscreenHint") }
          Hint { text: root.strings.t("gamingHint") }
        }

        Section {
          title: root.strings.t("advancedSettings")

          Repeater {
            model: [
              {key:"post", values:["default", "disabled", "enabled", "ultra"]},
              {key:"shadows", values:["default", "disabled", "low", "medium", "high", "ultra"]},
              {key:"volumetrics", values:["default", "disabled", "low", "medium", "high", "ultra"]},
              {key:"msaa", values:["default", "none", "x2", "x4", "x8"]}
            ]
            delegate: RowLayout {
              id: optionRow
              required property var modelData
              Layout.fillWidth: true
              Label { text: root.strings.t("setting_" + optionRow.modelData.key); Layout.fillWidth: true }
              Dropdown {
                Layout.preferredWidth: Commons.Style.space(230)
                showLabel: false
                value: root.draft[optionRow.modelData.key] || "default"
                options: optionRow.modelData.values.map(v => ({value:v, label:root.strings.t("option_" + v)}))
                onChanged: function(v) {
                  const next = Object.assign({}, root.draft)
                  next[optionRow.modelData.key] = v
                  root.draft = next
                }
              }
            }
          }
          Hint { text: root.strings.t("optionsApplyHint") }
        }

        Section {
          title: root.strings.t("videoCache")

          Hint { text: root.strings.t("cacheHint") }
          RowLayout {
            Layout.fillWidth: true
            Label { text: root.strings.t("cacheLimit"); Layout.fillWidth: true }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(230)
              showLabel: false
              value: String(root.limit)
              options: [0, 512, 1024, 2048, 5120, 10240].map(n => ({
                value: String(n),
                label: n === 0 ? root.strings.t("unlimited") : n < 1024 ? n + " MiB" : (n / 1024) + " GiB"
              }))
              onChanged: v => root.limit = Number(v)
            }
          }
          Hint {
            visible: root.limit > 0
            text: root.strings.t("cacheLimitHint")
          }
          Hint {
            visible: root.overLimit && root.limit > 0
            color: Commons.Color.warning
            text: root.strings.t("cacheOverLimit")
          }
          RowLayout {
            Layout.fillWidth: true
            Label {
              Layout.fillWidth: true
              text: root.cacheSize + " · " + root.strings.t("cacheFiles").arg(root.cacheFiles)
            }
            Button {
              text: root.strings.t("clearCache")
              enabled: root.canClear
              bordered: true
              onClicked: root.clearRequested()
            }
          }
          Hint { text: root.cacheStatus || root.strings.t(root.cacheActive ? "cacheActiveHint" : "cacheIdleHint") }
        }

        Section {
          title: root.strings.t("storageTitle")
          Hint { text: root.strings.t("storageHint") }
          Label {
            visible: !!root.sceneStorage.total
            text: root.strings.t("storageSize").arg(root.sceneStorage.total || "").arg(root.sceneStorage.files || 0)
          }
          Hint {
            visible: !!root.sceneStorage.error || !!root.sceneStorage.freed
            text: root.sceneStorage.error ? root.strings.t(root.sceneStorage.error)
              : root.strings.t("storageFreed").arg(root.sceneStorage.freed || "")
          }
          Hint {
            visible: root.confirmToken !== ""
            text: root.strings.t("storageConfirm").arg(root.sceneStorage.available || "")
            color: Commons.Color.warning
          }
          RowLayout {
            Layout.fillWidth: true
            Button {
              text: root.strings.t(root.confirmToken ? "cancel" : "refresh")
              bordered: true
              enabled: !root.storageBusy
              onClicked: {
                if (root.confirmToken) root.confirmToken = ""
                else root.storageRequested("")
              }
            }
            Item { Layout.fillWidth: true }
            Button {
              text: root.confirmToken ? root.strings.t("storageDelete")
                : root.strings.t("storageClean").arg(root.sceneStorage.available || "0 B")
              enabled: !!root.sceneStorage.token && !root.busy && !root.storageBusy
              bordered: true
              onClicked: {
                if (root.confirmToken) {
                  root.storageRequested(root.confirmToken)
                  root.confirmToken = ""
                } else root.confirmToken = root.sceneStorage.token
              }
            }
          }
        }
      }
    }

    RowLayout {
      Layout.alignment: Qt.AlignRight
      spacing: Commons.Style.space(8)
      Button { text: root.strings.t("cancel"); bordered: true; onClicked: root.hide() }
      Button { enabled: !root.busy; text: root.strings.t("save"); bordered: true; foreground: Commons.Color.accent; onClicked: root.save() }
    }
  }

  component Section: Rectangle {
    id: section
    property string title: ""
    default property alias content: body.data
    Layout.fillWidth: true
    implicitHeight: sectionLayout.implicitHeight + Commons.Style.space(24)
    radius: Commons.Style.cornerRadius
    color: Commons.Util.alpha(Commons.Color.foreground, 0.04)
    border.width: 1
    border.color: Commons.Util.alpha(Commons.Color.foreground, 0.12)

    ColumnLayout {
      id: sectionLayout
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: Commons.Style.space(12)
      spacing: Commons.Style.space(9)

      Heading { text: section.title }
      Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: 1
        color: Commons.Util.alpha(Commons.Color.foreground, 0.10)
      }
      ColumnLayout {
        id: body
        Layout.fillWidth: true
        spacing: Commons.Style.space(9)
      }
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
