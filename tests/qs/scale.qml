import QtQuick
import Quickshell
import "ui/components" as Plugin

ShellRoot {
  Plugin.PluginStrings { id: labels }
  Plugin.CatalogWindow {
    id: catalog
    translations: labels
    pluginScript: ""
    ownerScreen: ({ width: 1200, height: 675 })
    storage: ({ sceneStorage: {}, storageBusy: false, cacheSize: "", cacheFiles: 0, cacheActive: false, cacheBusy: false })
  }
  Plugin.SettingsWindow { id: settings; strings: labels }
  Timer {
    interval: 100
    running: true
    repeat: true
    property int step: 0
    onTriggered: {
      if (step === 0) {
        labels.scalePercent = "125"
        settings.open("30", "full", {}, "512", "always", "1", "1", false, {})
        settings.scaleChoice = "90"
        settings.hide()
      } else if (step === 1) {
        settings.open("30", "full", {}, "512", "always", "1", "1", false, {})
        console.log("reopen", settings.scaleChoice, catalog.contentScale, catalog.implicitWidth, catalog.implicitHeight)
        labels.scalePercent = "80"
      } else {
        console.log("reduced", catalog.contentScale, catalog.implicitWidth, catalog.implicitHeight)
        Qt.quit()
      }
      step++
    }
  }
}
