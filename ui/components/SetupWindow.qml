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
  property bool standalone: false
  required property PluginStrings strings
  required property string script
  required property var diagnostics
  required property bool checkingTools
  property bool initial: false
  property bool checked: false
  property bool failed: false
  property string choice: ""
  readonly property var typeScale: Commons.Style.font
  readonly property var issues: {
    if (!diagnostics.widget || !choice) return []
    if (choice === "personal") return diagnostics.video
    if (choice === "downloaded") return diagnostics.scenes
    return diagnostics.widget.concat(diagnostics.downloads)
  }
  signal checkTools()
  signal chosen(string tab)

  title: strings.t("setupTitle")
  modality: Qt.WindowModal
  color: Commons.Color.background
  width: Math.min(Math.round(Commons.Style.space(580) * root.strings.uiScale), Screen.width - 32)
  height: Math.min(Math.round(Commons.Style.space(toolInstall.plan ? 460 : toolInstall.visible ? 380 : 330) * root.strings.uiScale), Screen.height - 60)

  function start() {
    if (visible) { requestActivate(); return }
    if (lookup.running || writer.running) return
    if (checked) chosen("")
    else lookup.running = true
  }

  function open(first) {
    if (toolInstall.busy) return
    toolInstall.reset()
    initial = first
    failed = false
    choice = ""
    show()
    requestActivate()
  }

  function finish(tab) {
    if (writer.running) return
    failed = false
    writer.command = [Quickshell.env("LWM_PYTHON") || "python", script, "setup", "finish", tab]
    writer.running = true
  }

  Process {
    id: lookup
    command: root.standalone ? [Quickshell.env("LWM_PYTHON"), root.script, "setup"]
      : ["/bin/sh", "-c", 'command -v python >/dev/null 2>&1 || exit 127; exec python "$1" setup', "steam-wallpaper", root.script]
    stdout: StdioCollector { id: lookupOut }
    onExited: function(code) {
      if (code !== 0) { root.chosen(""); return }
      let data
      try { data = JSON.parse(lookupOut.text) }
      catch (_) { root.chosen(""); return }
      if (data.firstRun && !root.standalone) root.open(true)
      else {
        root.checked = true
        root.chosen(data.tab)
      }
    }
  }

  Process {
    id: writer
    onExited: function(code) {
      if (code !== 0) { root.failed = true; return }
      root.checked = true
      root.hide()
      root.chosen(command[4])
    }
  }

  Shortcut { sequence: "Escape"; enabled: !writer.running && !toolInstall.busy; onActivated: root.hide() }
  onClosing: event => { if (writer.running || toolInstall.busy) event.accepted = false }

  component Copy: Text {
    Layout.fillWidth: true
    textFormat: Text.PlainText
    color: Commons.Color.foreground
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
    wrapMode: Text.Wrap
  }

  ScaledColumn {
    factor: root.strings.uiScale
    inset: Commons.Style.space(20)
    spacing: Commons.Style.space(12)
    enabled: !writer.running
    Copy {
      text: root.strings.t(root.choice ? "setup_" + root.choice : "setupTitle")
      font.pixelSize: root.typeScale.heading
      font.bold: true
      color: Commons.Color.accent
    }
    Controls.ScrollView {
      id: scroll
      Layout.fillWidth: true
      Layout.fillHeight: true
      contentWidth: availableWidth
      clip: true
      ColumnLayout {
        width: scroll.availableWidth - Commons.Style.space(12)
        spacing: Commons.Style.space(12)
        Copy { visible: !root.choice; text: root.strings.t("setupIntro") }
        Repeater {
          model: ["personal", "catalog", "downloaded"]
          delegate: Button {
            required property string modelData
            visible: !root.choice
            Layout.fillWidth: true
            bordered: true
            leftAlign: true
            text: root.strings.t("setup_" + modelData)
            onClicked: {
              root.choice = modelData
              root.failed = false
              root.checkTools()
            }
          }
        }
        Copy {
          visible: !!root.choice
          text: root.choice ? root.strings.t("setupHelp_" + root.choice) : ""
        }
        Copy {
          visible: !!root.choice
          color: root.diagnostics.error || root.issues.length ? Commons.Color.warning : Commons.Color.accent
          text: root.checkingTools ? root.strings.t("diagChecking")
            : root.diagnostics.error ? root.strings.t(root.diagnostics.error)
            : root.issues.length ? root.strings.t("setupMissing").arg(root.issues.map(name => root.strings.toolName(name)).join(", "))
            : root.diagnostics.widget ? root.strings.t("diagFound") : ""
        }
        Copy {
          visible: root.issues.includes("ffmpeg") || root.issues.includes("ffprobe")
          text: root.strings.t("setupFFmpeg")
        }
        ToolInstaller {
          id: toolInstall
          strings: root.strings
          script: root.script
          tool: root.issues.includes("SteamCMD") ? "steamcmd"
            : root.issues.includes("linux-wallpaperengine") ? "renderer" : ""
          onInstalled: root.checkTools()
        }
        Button {
          visible: !toolInstall.plan && !toolInstall.busy && !!root.choice && (root.issues.length > 0 || !!root.diagnostics.error)
          enabled: !root.checkingTools
          text: root.strings.t("diagCheck")
          bordered: true
          onClicked: root.checkTools()
        }
      }
    }
    Copy { visible: root.failed; color: Commons.Color.warning; text: root.strings.t("setupFailed") }
    RowLayout {
      Layout.fillWidth: true
      visible: !toolInstall.busy && !toolInstall.plan
      Button {
        text: root.strings.t(root.choice ? "setupBack" : root.initial ? "setupSkip" : "cancel")
        bordered: true
        onClicked: {
          if (root.choice) { toolInstall.reset(); root.choice = ""; root.failed = false }
          else if (root.initial) root.finish("catalog")
          else root.hide()
        }
      }
      Item { Layout.fillWidth: true }
      Button {
        visible: !!root.choice
        text: root.strings.t("setupOpen")
        foreground: Commons.Color.accent
        bordered: true
        onClicked: root.finish(root.choice)
      }
    }
  }
}
