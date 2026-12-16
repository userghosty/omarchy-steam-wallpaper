pragma ComponentBehavior: Bound

import QtQml

QtObject {
  id: root
  property var jobs: []
  property bool running: false
  property bool paused: false
  readonly property var current: jobs.length ? jobs[0] : null
  signal startRequested(string itemId)

  function enqueue(itemId, title) {
    if (!/^[0-9]{1,20}$/.test(itemId) || jobs.some(job => job.itemId === itemId)) return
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
    // An unsupported project was downloaded, but cannot be applied.
    paused = code !== 0 && code !== 2
    if (!paused) {
      jobs = jobs.slice(1)
      Qt.callLater(root.advance)
    }
  }

  function retry() {
    if (!paused) return
    paused = false
    advance()
  }

  function remove(itemId) {
    if (!current || (current.itemId === itemId && !paused)) return
    if (current.itemId === itemId) paused = false
    jobs = jobs.filter(job => job.itemId !== itemId)
    advance()
  }

  function clearWaiting() {
    jobs = jobs.slice(0, 1)
  }
}
