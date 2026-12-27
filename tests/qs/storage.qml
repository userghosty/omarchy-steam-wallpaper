import QtQuick
import Quickshell
import "ui/components" as Plugin

ShellRoot {
  Plugin.VideoStorage {
    id: store
    script: Quickshell.env("TEST_PLUGIN")
  }

  Plugin.CatalogWindow {
    visible: false
    storage: store
    pluginScript: store.script
    translations: Plugin.PluginStrings {}
  }

  Timer {
    property int step: 0
    interval: 100
    running: !!store.script && Quickshell.env("XDG_STATE_HOME") === Quickshell.env("HOME") + "/test-state"
    repeat: true
    onTriggered: {
      if (store.cacheBusy || store.storageBusy) return
      switch (step++) {
      case 0:
        store.refreshCache()
        store.refreshCache()
        store.requestStorage("")
        break
      case 1:
        console.log("initial", store.cacheSize, store.cacheFiles, store.sceneStorage.total)
        store.setCacheLimit(512)
        break
      case 2:
        console.log("limit", store.cacheLimit, store.cacheOverLimit)
        store.clearCache()
        break
      case 3:
        console.log("clean", store.cacheMessage, store.cacheFreed, store.cacheFiles)
        store.clearCache()
        break
      case 4:
        console.log("empty", store.cacheMessage, store.cacheWarning)
        Qt.quit()
      }
    }
  }
}
