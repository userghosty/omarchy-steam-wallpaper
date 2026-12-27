pragma Singleton
import QtQuick

QtObject {
  function formatNumber(value) { return Number(value).toLocaleString(Qt.locale(), "f", 0) }
}
