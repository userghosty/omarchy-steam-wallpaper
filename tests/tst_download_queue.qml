import QtQuick
import QtTest
import "../ui/components"

TestCase {
  id: test
  name: "DownloadQueue"
  property var started: []
  property var queue: null

  Component {
    id: factory
    DownloadQueue {
      onStartRequested: itemId => test.started.push(itemId)
    }
  }

  function init() {
    started = []
    queue = createTemporaryObject(factory, test)
    queue.enqueue("123", "First")
    queue.enqueue("456", "Second")
    queue.enqueue("789", "")
  }

  function test_serial() {
    queue.enqueue("123", "")
    queue.enqueue("456", "")
    queue.enqueue("bad", "")
    compare(queue.jobs.length, 3)
    compare(started, ["123"])
    queue.finish(0)
    tryCompare(queue, "running", true)
    compare(started, ["123", "456"])
    queue.finish(2)
    tryCompare(queue, "running", true)
    compare(queue.current.title, "789")
    compare(started, ["123", "456", "789"])
    queue.finish(0)
    compare(queue.current, null)
  }

  function test_pauseRetryAndSkip() {
    queue.finish(3)
    verify(queue.paused)
    queue.enqueue("999", "Fourth")
    compare(started, ["123"])
    queue.retry()
    queue.retry()
    compare(started, ["123", "123"])
    queue.finish(1)
    queue.remove("123")
    compare(started, ["123", "123", "456"])
    verify(!queue.paused)
    queue.finish(5)
    queue.clearWaiting()
    queue.remove("456")
    compare(queue.jobs.length, 0)
    verify(!queue.paused)
  }

  function test_removeWaiting() {
    queue.remove("123")
    queue.remove("456")
    compare(queue.jobs.map(job => job.itemId), ["123", "789"])
    queue.clearWaiting()
    compare(queue.jobs.length, 1)
    queue.finish(0)
    compare(started, ["123"])
  }
}
