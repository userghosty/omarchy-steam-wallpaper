pragma ComponentBehavior: Bound

import QtQml

QtObject {
  id: root
  property var storage: null
  property var jobs: []
  property bool running: false
  property bool paused: false
  readonly property var current: jobs.length ? jobs[0] : null
  signal startRequested(string itemId)

  signal pauseRestored(string itemId, int code)

  function restore(data) {
    jobs = data.jobs
    paused = data.paused
    if (paused && current) pauseRestored(current.itemId, data.error)
    advance()
  }

  function enqueue(itemId, title) {
    if (!/^[0-9]{1,20}$/.test(itemId) || jobs.some(job => job.itemId === itemId)) return
    if (storage) return storage.request(["enqueue", itemId, (title || itemId).slice(0, 180)])
    jobs = jobs.concat([{ itemId: itemId, title: title || itemId }])
    advance()
  }

  function advance() {
    if (!current || running || paused) return
    running = true
    startRequested(current.itemId)
  }

  function finish(code) {
    if (!running) return
    running = false
    if (storage) return storage.completed(code)
    // An unsupported project was downloaded, but cannot be applied.
    paused = code !== 0 && code !== 2
    if (!paused) {
      jobs = jobs.slice(1)
      Qt.callLater(root.advance)
    }
  }

  function retry() {
    if (!paused) return
    if (storage) return storage.request(["retry", current.itemId])
    paused = false
    advance()
  }

  function remove(itemId) {
    if (!current || (current.itemId === itemId && !paused)) return
    if (storage) return storage.request(["remove", itemId])
    if (current.itemId === itemId) paused = false
    jobs = jobs.filter(job => job.itemId !== itemId)
    advance()
  }

  function clearWaiting() {
    if (storage && current) return storage.request(["clear", current.itemId])
    jobs = jobs.slice(0, 1)
  }
}
