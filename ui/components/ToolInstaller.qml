pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons as Commons
import qs.Ui

ColumnLayout {
  id: root
  required property PluginStrings strings
  required property string script
  required property string tool
  readonly property bool busy: installer.running
  readonly property var typeScale: Commons.Style.font
  property var plan: null
  property string message: ""
  property bool confirming: false
  signal installed()

  Layout.fillWidth: true
  spacing: Commons.Style.space(9)
  visible: !!tool || busy || !!message

  function reset() {
    plan = null
    message = ""
    confirming = false
  }

  function run(confirmed) {
    if (!tool || busy || (confirmed && !plan)) return
    message = ""
    confirming = confirmed
    installer.command = [Quickshell.env("LWM_PYTHON") || "python", script, "install-tool", tool].concat(confirmed ? ["--confirm"] : [])
    installer.running = true
  }

  Process {
    id: installer
    stdout: StdioCollector { id: output }
    onExited: function(code) {
      let data
      try { data = JSON.parse(output.text) }
      catch (_) { data = {} }
      root.plan = null
      if (code !== 0) root.message = data.error || (code === 9 ? "configError" : "installFailed")
      else if (data.installed) {
        root.message = "installDone"
        root.installed()
      } else if (data.url && data.destination) root.plan = data
      else root.message = "installFailed"
    }
  }

  component Info: Text {
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    color: Commons.Color.foreground
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
  }

  Button {
    visible: !!root.tool && !root.plan && !root.busy
    text: root.strings.t(root.tool === "steamcmd" ? "installSteam" : "installRenderer")
    bordered: true
    onClicked: root.run(false)
  }
  Info {
    visible: !!root.message
    color: root.message === "installDone" ? Commons.Color.accent : Commons.Color.warning
    text: root.message ? root.strings.t(root.message) : ""
  }
  Info {
    visible: !!root.plan
    text: root.plan ? root.plan.name + " · " + (root.plan.size / 1048576).toFixed(1) + " MiB\n"
      + root.plan.url + "\n→ " + root.plan.destination + "\n"
      + "python plugin.py install-tool " + root.tool + " --confirm" : ""
  }
  Info {
    visible: !!root.plan && !root.busy
    text: root.strings.t("installNotice") + (root.tool === "steamcmd" ? " " + root.strings.t("install32") : "")
  }
  Info {
    visible: root.busy
    text: root.strings.t(root.confirming ? "installRunning" : "diagChecking")
    color: Commons.Color.accent
  }
  RowLayout {
    visible: !!root.plan
    Button {
      text: root.strings.t("cancel")
      bordered: true
      onClicked: {
        if (installer.running) installer.signal(15)
        else root.reset()
      }
    }
    Button {
      visible: !root.busy
      text: root.strings.t("installConfirm")
      foreground: Commons.Color.accent
      bordered: true
      onClicked: root.run(true)
    }
  }
}
