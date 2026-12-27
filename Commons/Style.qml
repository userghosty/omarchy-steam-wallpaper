pragma Singleton
import QtQuick

QtObject {
  readonly property int cornerRadius: 8
  readonly property var font: ({family: "sans-serif", body: 14, bodySmall: 12, title: 16, heading: 19})
  function space(n) { return n }
  function duration(n) { return n }
  function hoverFillFor(c, accent, urgent) { return Qt.alpha(c, 0.12) }
  function pressedFillFor(c, accent, urgent) { return Qt.alpha(c, 0.32) }
  function selectedFillFor(c, accent, urgent) { return Qt.alpha(c, 0.2) }
}
