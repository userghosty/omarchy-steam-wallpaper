import QtQuick
import QtTest
import "../ui/components"

TestCase {
  name: "PlaybackProfiles"
  PlaybackProfiles { id: profiles }

  function init() {
    profiles.load("30", "full", { fullscreen: "pause", battery: "continue", shadows: "high" }, false)
  }

  function test_unconfiguredVideoIsNotBalanced() {
    compare(profiles.current, "Off")
    profiles.select(profiles.presets[1])
    compare(profiles.current, "Balanced")
    verify(profiles.configured)
  }

  function test_switchAndReopen() {
    const expected = [
      ["Gaming", "30", "full", "game", "continue"],
      ["Balanced", "30", "full", "pause", "continue"],
      ["Performance", "60", "full", "pause", "continue"],
      ["Battery", "15", "half", "pause", "pause"]
    ]
    for (const preset of profiles.presets) {
      profiles.select(preset)
      const row = expected.find(entry => entry[0] === preset.name)
      compare([profiles.current, profiles.fps, profiles.quality, profiles.options.fullscreen, profiles.options.battery], row)
      compare(profiles.options.shadows, "high")
      profiles.load(profiles.fps, profiles.quality, profiles.options, true, profiles.before)
      compare(profiles.current, preset.name)
    }
  }

  function test_restoreAfterSwitchAndRestart() {
    profiles.load("15", "full", {fullscreen:"continue", battery:"pause", post:"enabled"}, true)
    profiles.select(profiles.presets[0])
    profiles.select(profiles.presets[2])
    profiles.load(profiles.fps, profiles.quality, profiles.options, true, JSON.parse(JSON.stringify(profiles.before)))
    profiles.disable()
    compare(profiles.current, "Off")
    compare(profiles.fps, "15")
    compare(profiles.quality, "full")
    compare(profiles.options.fullscreen, "continue")
    compare(profiles.options.battery, "pause")
    compare(profiles.options.post, "enabled")
    verify(profiles.configured)
  }

  function test_disableRestoresOriginalVideo() {
    profiles.select(profiles.presets[3])
    profiles.disable()
    verify(!profiles.configured)
    compare(profiles.before, null)
  }

  function test_customAndCancel() {
    const saved = profiles.options
    profiles.select(profiles.presets[3])
    profiles.fps = "120"
    compare(profiles.current, "Custom")
    profiles.load("30", "full", saved, true)
    compare(profiles.current, "Off")
  }
}
