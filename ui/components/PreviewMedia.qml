pragma ComponentBehavior: Bound

import QtQuick
import QtMultimedia

Item {
  id: root
  property url videoUrl
  property url imageUrl
  property bool crop: false
  readonly property bool hasVideo: videoUrl.toString() !== ""
  clip: true

  AnimatedImage {
    objectName: "previewImage"
    anchors.fill: parent
    source: root.imageUrl
    asynchronous: true
    cache: false
    fillMode: root.crop ? Image.PreserveAspectCrop : Image.PreserveAspectFit
    visible: !root.hasVideo || player.playbackState !== MediaPlayer.PlayingState
    playing: visible
  }

  VideoOutput {
    id: output
    anchors.fill: parent
    fillMode: root.crop ? VideoOutput.PreserveAspectCrop : VideoOutput.PreserveAspectFit
    visible: player.playbackState === MediaPlayer.PlayingState
  }

  MediaPlayer {
    id: player
    objectName: "previewPlayer"
    source: root.videoUrl
    videoOutput: output
    loops: MediaPlayer.Infinite
    autoPlay: root.hasVideo
  }
}
