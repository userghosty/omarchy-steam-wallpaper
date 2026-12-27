import QtQuick
import Quickshell

ShellRoot {
  Controller {
    id: controller
    standalone: Quickshell.env("TEST_MODE") === "standalone"
    online: false
    onPlaylistChanged: console.log("playlist-state", playlist.name || "off")
    onScheduleChanged: console.log("schedule-state", Object.keys(schedule.entries || {}).length)
    onDownloadIdChanged: console.log("queue-head", downloadId || "empty")
    onHistoryIdsChanged: console.log("history-size", historyIds.length)
    Component.onCompleted: console.log("controller-ready")
  }
}
