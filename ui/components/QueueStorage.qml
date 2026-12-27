pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

Scope {
  id: root
  required property string script
  property var pending: []
  signal loaded(var data)
  signal failed()

  Component.onCompleted: request([])

  function request(args) {
    pending.push(args)
    if (!worker.running) dispatch()
  }

  function dispatch() {
    worker.command = [Quickshell.env("LWM_PYTHON") || "python", script, "download-queue"].concat(pending.shift())
    worker.running = true
  }

  function completed(code) {
    // A previous shell or the interactive login may still own download.lock.
    if (code === 8) waitForSteam.restart()
    else request([])
  }

  Timer {
    id: waitForSteam
    interval: 3000
    onTriggered: root.request([])
  }

  Process {
    id: worker
    stdout: StdioCollector { id: output }
    onExited: function(code) {
      if (code !== 0) root.failed()
      // Never start a job from a stale response while later edits are queued.
      if (root.pending.length) {
        root.dispatch()
        return
      }
      if (code !== 0 || waitForSteam.running) return
      try {
        root.loaded(JSON.parse(output.text))
      } catch (e) {
        root.failed()
      }
    }
  }
}
