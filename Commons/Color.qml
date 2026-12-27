pragma Singleton
import QtQuick

QtObject {
  readonly property color background: "#1a1b26"
  readonly property color foreground: "#c0caf5"
  readonly property color muted: "#939fc2"
  readonly property color accent: "#7aa2f7"
  readonly property color urgent: "#f7768e"
  readonly property color warning: "#e0af68"
  readonly property var popups: ({text: foreground})
}
