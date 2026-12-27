import unittest

from core.wallpaper.resources import gpu_usage, renderer_layers


class ResourceTests(unittest.TestCase):
    def test_overlap_is_per_monitor_and_pids_are_unique(self):
        video = {"namespace": "owe-background", "pid": 42}
        scene = {"namespace": "linux-wallpaperengine", "pid": 43}
        screens = {"A": {"levels": {"0": [video, video, {"namespace": "bar", "pid": 9}]}},
                   "B": {"levels": {"1": [scene]}}}
        self.assertEqual(renderer_layers(screens), ({42, 43}, False))
        screens["B"]["levels"]["1"].append(video)
        self.assertEqual(renderer_layers(screens), ({42, 43}, True))
        screens["B"]["levels"]["1"][0]["namespace"] = "desktop"
        self.assertEqual(renderer_layers(screens), ({42, 43}, True))

    def test_gpu_columns_and_missing_measurements(self):
        data = """# gpu pid type sm dec fb command
0 10 G 10 0 900 browser
0 42 G - 4 372 owe-render
0 43 G 7 0 1200 linux-wallpaper"""
        self.assertEqual(gpu_usage(data, {42}), {"dec": 4, "fb": 372})
        self.assertEqual(gpu_usage(data, {42, 43}), {"fb": 1572})
        self.assertEqual(gpu_usage(data, {42, 44}), {})

    def test_adapter_detection_and_unknown_metrics(self):
        import tempfile
        from pathlib import Path
        from core.wallpaper.hardware import adapters

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, vendor in enumerate(("0x1002", "0x8086", "0x10de")):
                device = root / f"card{index}" / "device"
                device.mkdir(parents=True)
                (device / "vendor").write_text(vendor)
            (root / "card0/device/gpu_busy_percent").write_text("0")
            (root / "card0/device/mem_info_vram_used").write_text("1048576")
            (root / "card1/device/gpu_busy_percent").write_text("invalid")
            result = adapters(root)
            self.assertEqual([x["vendor"] for x in result], ["AMD", "Intel", "NVIDIA"])
            self.assertEqual(result[0]["gpu"], 0)
            self.assertEqual(result[0]["vram"], 1)
            self.assertIsNone(result[1]["gpu"])
            self.assertIsNone(result[2]["vram"])
