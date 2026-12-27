import QtQuick
import Quickshell
import Quickshell.Io

ShellRoot {
  Controller {
    id: controller
    standalone: true
    online: false
    ownerScreen: Quickshell.screens[0] ?? null
    Component.onCompleted: openCatalog()
  }

  IpcHandler {
    target: "manager"
    function show(): void { controller.openCatalog() }
    function quit(): void { Qt.quit() }
  }
}
