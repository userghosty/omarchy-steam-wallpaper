import QtQuick
import Quickshell
import qs.Ui as Ui

Ui.BarWidget {
  id: root
  moduleName: "kaba4ok.live-wallpaper"
  implicitWidth: icon.implicitWidth
  implicitHeight: icon.implicitHeight

  Controller {
    id: controller
    ownerScreen: (root.QsWindow.window as QsWindow)?.screen ?? null
  }

  Timer {
    id: wheelCooldown
    interval: 250
  }

  Ui.WidgetButton {
    id: icon
    anchors.fill: parent
    bar: root.bar
    text: "󰋩"
    active: controller.activeId !== ""
    dimmed: !active
    pressFeedbackButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
    tooltipText: controller.tooltip
    onWheelMoved: function(delta) {
      if (!delta) return
      const ready = !wheelCooldown.running
      wheelCooldown.restart()
      if (ready) controller.run(delta > 0 ? "next-favorite" : "previous-favorite", "")
    }
    onPressed: function(button) {
      if (button === Qt.LeftButton) controller.run("toggle", "")
      if (button === Qt.MiddleButton) controller.run("random-favorite", "")
      if (button === Qt.RightButton) {
        if (controller.catalogOpen) controller.close()
        else controller.openCatalog()
      }
    }
  }

}
