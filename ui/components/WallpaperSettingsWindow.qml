pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons as Commons
import qs.Ui

Window {
  id: root
  required property PluginStrings strings
  required property string script
  readonly property var typeScale: Commons.Style.font
  property var themeBinding: ({})
  property bool themeBindingBusy: false
  signal themeBindingRequested(var args)
  property bool scene: false
  property string key: ""
  property string name: ""
  property string fps: "30"
  property string quality: "full"
  property bool custom: false
  property bool failed: false
  signal saved()

  title: strings.t("wallpaperSettings")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Commons.Style.space(540), Screen.width - 40)
  height: body.implicitHeight + 36

  function open(item, globalFps, globalQuality) {
    if (writer.running) return
    key = item.workshopId
    scene = item.kind === "scene"
    name = item.title
    custom = !!item.renderSettings
    fps = custom ? String(item.renderSettings.fps) : globalFps
    quality = custom ? item.renderSettings.quality : globalQuality
    failed = false
    show()
    requestActivate()
  }

  function save(reset) {
    writer.command = [Quickshell.env("LWM_PYTHON") || "python", script, "wallpaper-settings", key].concat(reset ? ["reset"] : [fps, quality])
    writer.running = true
  }

  Process {
    id: writer
    onExited: code => {
      root.failed = code !== 0
      if (!code) {
        root.hide()
        root.saved()
      }
    }
  }

  ScenePropertiesWindow {
    id: propertiesWindow
    strings: root.strings
    script: root.script
    transientParent: root
  }
  onVisibleChanged: if (!visible) propertiesWindow.hide()
  Shortcut { sequence: "Escape"; onActivated: root.hide() }
  component Copy: Text {
    textFormat: Text.PlainText
    color: Commons.Color.foreground
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
    Layout.fillWidth: true
  }
  ColumnLayout {
    id: body
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: parent.top
    anchors.margins: 18
    enabled: !writer.running
    spacing: 14
    Copy { text: root.name; font.bold: true; elide: Text.ElideRight }
    Button {
      visible: root.scene
      text: root.strings.t("sceneProperties")
      onClicked: propertiesWindow.open(root.key)
    }
    RowLayout {
      Copy { text: "FPS" }
      Dropdown {
        Layout.preferredWidth: Commons.Style.space(210)
        showLabel: false
        value: root.fps
        options: ["15", "30", "60", "120"]
        onChanged: value => root.fps = value
      }
    }
    RowLayout {
      Copy { text: root.strings.t("quality") }
      Dropdown {
        Layout.preferredWidth: Commons.Style.space(210)
        showLabel: false
        value: root.quality
        options: ["full", "half", "quarter"].map(v => ({ value: v, label: root.strings.t("quality_" + v) }))
        onChanged: value => root.quality = value
      }
    }
    Copy {
      wrapMode: Text.Wrap
      text: root.strings.t(root.failed ? "wallpaperSaveFailed" : "wallpaperSettingsHint")
    }
    Copy {
      visible: !!root.themeBinding.theme
      wrapMode: Text.Wrap
      text: root.strings.t("themeBindingHint").arg(root.themeBinding.theme)
    }
    RowLayout {
      visible: !!root.themeBinding.theme
      Layout.fillWidth: true
      Button {
        enabled: !root.themeBindingBusy
        text: root.strings.t(root.themeBinding.bindings?.[root.themeBinding.theme] === root.key ? "themeUnbind" : "themeBind")
        onClicked: root.themeBindingRequested(root.themeBinding.bindings?.[root.themeBinding.theme] === root.key
          ? ["unbind",root.themeBinding.theme] : ["bind",root.themeBinding.theme,root.key])
      }
    }
    RowLayout {
      Layout.fillWidth: true
      Button {
        visible: root.custom
        text: root.strings.t("useGlobalSettings")
        onClicked: root.save(true)
      }
      Item { Layout.fillWidth: true }
      Button { text: root.strings.t("cancel"); onClicked: root.hide() }
      Button { text: root.strings.t("save"); bordered: true; onClicked: root.save(false) }
    }
  }
}
