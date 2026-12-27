pragma Singleton
import QtQuick

QtObject {
  function alpha(c, opacity) { return Qt.alpha(c, opacity) }
  function fileUrl(path) { return "file://" + path.split("/").map(part => encodeURIComponent(part)).join("/") }
}
