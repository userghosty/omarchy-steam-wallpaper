import QtQuick
import QtTest
import QtMultimedia
import "../ui/components"

Item {
  width: 320
  height: 240

  PreviewOverlay {
    id: overlay
    width: 240
    height: 160
    videoUrl: Qt.resolvedUrl("sample.mp4")
  }

  TestCase {
    name: "VideoPreview"
    when: windowShown

    function test_animatedImage() {
      mouseMove(parent, 300, 210)
      overlay.videoUrl = ""
      overlay.imageUrl = Qt.resolvedUrl("preview.gif")
      mouseMove(overlay, 50, 50)
      tryCompare(overlay, "loaded", true)
      const animation = findChild(overlay, "previewImage")
      tryVerify(() => animation.frameCount > 1 && animation.currentFrame > 0)
      mouseMove(parent, 300, 210)
      tryCompare(overlay, "loaded", false)
    }

    function test_onlineModes() {
      mouseMove(parent, 300, 210)
      overlay.remote = true
      overlay.videoUrl = ""
      overlay.imageUrl = Qt.resolvedUrl("preview.gif")
      overlay.mode = "always"
      verify(overlay.animateImage)
      overlay.paused = true
      verify(!overlay.animateImage)
      overlay.paused = false
      verify(overlay.animateImage)
      overlay.mode = "hover"
      verify(!overlay.animateImage)
      mouseMove(overlay, 50, 50)
      tryCompare(overlay, "animateImage", true)
      verify(!overlay.loaded)
      overlay.mode = "off"
      verify(!overlay.animateImage)
      verify(overlay.enabled)
      overlay.remote = false
      overlay.mode = "hover"
    }

    function test_hoverAndRelease() {
      overlay.imageUrl = ""
      overlay.videoUrl = Qt.resolvedUrl("sample.mp4")
      mouseMove(parent, 300, 210)
      verify(!overlay.loaded)
      mouseMove(overlay, 50, 50)
      verify(!overlay.loaded)
      tryCompare(overlay, "loaded", true)
      const player = findChild(overlay, "previewPlayer")
      verify(player !== null)
      compare(player.audioOutput, null)
      tryVerify(() => player.position > 0)
      overlay.paused = true
      tryCompare(overlay, "loaded", false)
      overlay.paused = false
      tryCompare(overlay, "loaded", true)
      mouseMove(parent, 300, 210)
      tryCompare(overlay, "loaded", false)
    }
  }
}
