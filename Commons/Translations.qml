import QtQuick
import Quickshell.Io

QtObject {
  id: root
  required property url directory
  function catalogPath(lang) { return decodeURIComponent(directory.toString().slice(7)) + "/" + lang + ".json" }
  function parseCatalog(text) {
    try { return JSON.parse(text) } catch (_) { return {} }
  }
  readonly property FileView english: FileView { blockLoading: true; path: root.catalogPath("en") }
  readonly property FileView russian: FileView { blockLoading: true; path: root.catalogPath("ru") }
  readonly property var englishStrings: parseCatalog(english.text())
  readonly property var localized: Qt.locale().name.startsWith("ru") ? parseCatalog(russian.text()) : ({})
  function t(key) { return localized[key] ?? englishStrings[key] ?? key }
}
