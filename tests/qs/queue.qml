import QtQuick
import Quickshell
import "ui/components" as Plugin

ShellRoot {
  id: root
  property int step: 0
  Plugin.QueueStorage {
    id: store
    script: Quickshell.env("TEST_PLUGIN")
    onFailed: { console.log("failed"); Qt.quit() }
    onLoaded: data => {
      queue.restore(data)
      if (root.step === 0) {
        root.step++
        queue.enqueue("222", "Second")
        queue.enqueue("333", "Third")
        queue.enqueue("222", "Duplicate")
        queue.retry()
      }
    }
  }
  Plugin.DownloadQueue {
    id: queue
    storage: store
    onPauseRestored: (key, code) => console.log("paused", key, code)
    onStartRequested: key => {
      console.log("start", key, jobs.map(j => j.itemId).join(","))
      if (root.step === 1) {
        root.step++
        finish(8)
      } else {
        Qt.quit()
      }
    }
  }
}
