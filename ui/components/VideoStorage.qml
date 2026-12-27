pragma ComponentBehavior: Bound
import Quickshell
import Quickshell.Io

Scope {
  id: root
  required property string script
  readonly property bool cacheBusy: cacheProc.running
  readonly property bool storageBusy: storageProc.running
  readonly property bool cacheOverLimit: cacheLimit > 0 && cacheBytes > cacheLimit * 1024 * 1024
  readonly property bool cacheWarning: cacheMessage !== "" && cacheMessage !== "cacheCleared" && cacheMessage !== "cacheAlreadyEmpty"
  property var sceneStorage: ({})
  property int cacheLimit: 0
  property double cacheBytes: 0
  readonly property string cacheSize: formatBytes(cacheBytes)
  property int cacheFiles: 0
  property bool cacheActive: false
  property string cacheMessage: ""
  property string cacheFreed: ""
  property bool cacheRefreshPending: false

  function formatBytes(value) {
    if (!value || value <= 0) return "0 B"
    const units = ["B", "KiB", "MiB", "GiB", "TiB"]
    let amount = Number(value)
    let unit = 0
    while (amount >= 1024 && unit < units.length - 1) {
      amount /= 1024
      unit++
    }
    return amount.toFixed(unit === 0 || amount >= 10 ? 0 : 1) + " " + units[unit]
  }

  function requestStorage(token) {
    if (storageProc.running) return
    root.sceneStorage = ({})
    storageProc.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "scene-storage"].concat(token ? ["clean", token] : [])
    storageProc.running = true
  }

  function refreshCache() {
    if (cacheProc.running) {
      cacheRefreshPending = true
      return
    }
    cacheProc.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "video-cache"]
    cacheProc.running = true
  }

  function clearCache() {
    if (cacheProc.running) return
    cacheMessage = ""
    cacheProc.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "video-cache", "clean"]
    cacheProc.running = true
  }

  function setCacheLimit(limit) {
    if (limit === cacheLimit) return
    cacheProc.command = [Quickshell.env("LWM_PYTHON") || "python", root.script, "video-cache", "limit", String(limit)]
    cacheProc.running = true
  }

  Process {
    id: storageProc
    stdout: StdioCollector { id: storageOut }
    onExited: function(code) {
      if (code !== 0) {
        root.sceneStorage = { error: code === 8 ? "storageBusy" : "storageError" }
        return
      }
      try {
        const data = JSON.parse(storageOut.text)
        root.sceneStorage = {
          total: root.formatBytes(data.bytes), files: data.files,
          available: root.formatBytes(data.available), token: data.token,
          freed: data.freedBytes ? root.formatBytes(data.freedBytes) : ""
        }
      } catch (_) {
        root.sceneStorage = { error: "storageError" }
      }
    }
  }

  Process {
    id: cacheProc
    stdout: StdioCollector { id: cacheOut }
    onExited: function(code) {
      const clearing = command[3] === "clean"
      if (code !== 0) {
        root.cacheMessage = code === 8 ? "cacheBusy" : "cacheError"
      } else {
        let data
        try {
          data = JSON.parse(cacheOut.text)
          root.cacheLimit = Number(data.limitMiB) || 0
          root.cacheBytes = Number(data.bytes) || 0
          root.cacheFiles = Number(data.files) || 0
          root.cacheActive = !!data.active
          if (clearing) {
            root.cacheFreed = root.formatBytes(Number(data.freedBytes) || 0)
            root.cacheMessage = (Number(data.freedFiles) || 0) > 0 ? "cacheCleared" : "cacheAlreadyEmpty"
          } else {
            root.cacheMessage = ""
          }
        } catch (_) {
          root.cacheMessage = "cacheError"
        }
      }
      if (root.cacheRefreshPending) {
        root.cacheRefreshPending = false
        root.refreshCache()
      }
    }
  }
}
