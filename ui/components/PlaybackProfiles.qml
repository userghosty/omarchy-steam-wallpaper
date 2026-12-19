pragma ComponentBehavior: Bound
import QtQuick

QtObject {
  readonly property var presets: [
    { name: "Gaming", fps: "30", quality: "full", fullscreen: "game", battery: "continue" },
    { name: "Balanced", fps: "30", quality: "full", fullscreen: "pause", battery: "continue" },
    { name: "Performance", fps: "60", quality: "full", fullscreen: "pause", battery: "continue" },
    { name: "Battery", fps: "15", quality: "half", fullscreen: "pause", battery: "pause" }
  ]
  property string fps: "30"
  property string quality: "full"
  property var options: ({})
  property bool configured: false
  readonly property string current: configured ? (presets.find(p =>
    p.fps === fps && p.quality === quality && p.fullscreen === options.fullscreen
    && p.battery === options.battery)?.name || "Custom") : "Original"

  function load(rate, resolution, sceneOptions, explicit) {
    fps = rate
    quality = resolution
    options = Object.assign({}, sceneOptions)
    configured = explicit
  }

  function select(preset) {
    load(preset.fps, preset.quality, Object.assign({}, options, {
      fullscreen: preset.fullscreen, battery: preset.battery
    }), true)
  }
}
