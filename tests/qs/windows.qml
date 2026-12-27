import QtQuick
import Quickshell
import "ui/components" as Plugin

ShellRoot {
  id: root
  property int saves: 0

  Plugin.PluginStrings { id: labels }
  Plugin.RenameWindow {
    id: renameWindow
    strings: labels
    script: Quickshell.env("TEST_PLUGIN")
    onSaved: root.saves++
  }
  Plugin.PreviewWindow {
    id: preview
    strings: labels
  }

  function hasImage(item) {
    if (item.objectName === "previewImage") return item.status === Image.Ready
    return item.children.some(child => root.hasImage(child))
  }

  Timer {
    property int step: 0
    interval: 100
    running: !!renameWindow.script && Quickshell.env("XDG_STATE_HOME") === Quickshell.env("HOME") + "/test-state"
    repeat: true
    onTriggered: {
      switch (step) {
      case 0:
        preview.open("", Qt.resolvedUrl("preview.png").toString())
        break
      case 1:
        if (!root.hasImage(preview.contentItem)) return
        console.log("preview", preview.visible)
        preview.hide()
        break
      case 2:
        console.log("closed", preview.visible, root.hasImage(preview.contentItem))
        renameWindow.open({ workshopId: "123", title: "Original" })
        renameWindow.save("Новое имя")
        break
      case 3:
        if (root.saves !== 1) return
        console.log("saved", renameWindow.visible)
        renameWindow.open({ workshopId: "123", title: "Новое имя", originalTitle: "Original" })
        renameWindow.save("Original")
        break
      case 4:
        if (root.saves !== 2) return
        renameWindow.open({ workshopId: "bad", title: "Invalid" })
        renameWindow.save("Rejected")
        break
      case 5:
        if (!renameWindow.failed) return
        console.log("failed", renameWindow.visible, root.saves)
        Qt.quit()
      }
      step++
    }
  }
}
