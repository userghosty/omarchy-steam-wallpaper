import unittest
from unittest.mock import patch

from core.wallpaper import benchmark


class BenchmarkTests(unittest.TestCase):
    def test_missing_values_and_separate_devices(self):
        rows = benchmark.summarize([
            {"cpu": 0, "ram": None, "adapters": [
                {"vendor": "AMD", "card": "card0", "gpu": 10},
                {"vendor": "AMD", "card": "card1", "gpu": 40}]},
            {"cpu": 12, "ram": 100, "adapters": [
                {"vendor": "AMD", "card": "card0", "gpu": 0}]},
        ])
        self.assertEqual([(r["avg"], r["peak"], r["samples"]) for r in rows],
                         [(6, 12, 2), (100, 100, 1), (None, None, 0), (None, None, 0),
                          (5, 10, 2), (None, None, 0), (40, 40, 1), (None, None, 0)])

    @patch.object(benchmark, "current_layers", return_value=(set(), False))
    def test_inactive(self, layers):
        self.assertEqual(benchmark.run(), {"error": "benchInactive"})

    @patch.object(benchmark, "sample", return_value={"cpu": 1, "adapters": []})
    @patch.object(benchmark, "current_layers", return_value=({1}, False))
    @patch.object(benchmark, "time")
    def test_duration_and_switch(self, clock, layers, sample):
        now = 0

        def advance(seconds):
            nonlocal now
            now += seconds

        clock.monotonic.side_effect = lambda: now
        clock.sleep.side_effect = advance
        self.assertEqual(benchmark.run()["rows"][0]["samples"], 15)
        self.assertEqual(now, 15)
        layers.side_effect = [({1}, False), ({2}, False)]
        self.assertEqual(benchmark.run(), {"error": "benchChanged"})

    def test_only_sustained_process_load_triggers_tuning(self):
        rows = benchmark.summarize([{"cpu": 2, "adapters": [
            {"vendor": "AMD", "card": "card0", "gpu": 99}]}] * 15)
        self.assertEqual(benchmark.recommend(rows, {}), ("benchKeep", None))
        self.assertEqual(benchmark.recommend(rows[2:], {}), ("benchUnknown", None))
        rows[0].update(avg=50, samples=2)
        self.assertEqual(benchmark.recommend(rows, {}), ("benchUnknown", None))

    def test_lower_one_setting_at_a_time(self):
        config = {"fps": 60, "quality": "full"}
        rows = benchmark.summarize([{"cpu": 30, "sm": 40, "adapters": []}] * 10)
        self.assertEqual(benchmark.recommend(rows, config)[1], {"fps": 30, "quality": "full"})
        config["fps"] = 30
        self.assertEqual(benchmark.recommend(rows, config)[1], {"fps": 30, "quality": "half"})
        config.update(fps=15, quality="quarter")
        self.assertEqual(benchmark.recommend(rows, config), ("benchMinimum", None))
