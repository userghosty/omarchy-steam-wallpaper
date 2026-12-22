import QtQuick
import qs.Commons as Commons

QtObject {
  id: root
  property string scalePercent: "100"
  readonly property real uiScale: Number(scalePercent) / 100
  property string preference: "system"
  readonly property Commons.Translations systemStrings: Commons.Translations {
    directory: Qt.resolvedUrl("../../i18n")
  }
  readonly property Commons.WatchedFile russianFile: Commons.WatchedFile {
    path: root.systemStrings.catalogPath("ru")
  }
  readonly property var russian: systemStrings.parseCatalog(russianFile.text)

  function toolName(name) {
    if (name === "assets") return t("diagAssets")
    if (name === "sequence") return t("diagSequence")
    if (name === "probeFailed") return t("diagProbe")
    if (name === "inotifywait") return "inotifywait (inotify-tools)"
    return name
  }

  function t(key) {
    if (preference === "system") return systemStrings.t(key)
    if (preference === "ru" && typeof russian[key] === "string") return russian[key]
    return systemStrings.englishStrings[key] ?? key
  }
}
