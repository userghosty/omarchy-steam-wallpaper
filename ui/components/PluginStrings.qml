import QtQuick
import qs.Commons as Commons

QtObject {
  id: root
  property string preference: "system"
  readonly property Commons.Translations systemStrings: Commons.Translations {
    directory: Qt.resolvedUrl("../../i18n")
  }
  readonly property Commons.WatchedFile russianFile: Commons.WatchedFile {
    path: root.systemStrings.catalogPath("ru")
  }
  readonly property var russian: systemStrings.parseCatalog(russianFile.text)

  function t(key) {
    if (preference === "system") return systemStrings.t(key)
    if (preference === "ru" && typeof russian[key] === "string") return russian[key]
    return systemStrings.englishStrings[key] ?? key
  }
}
