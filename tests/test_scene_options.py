import json
import tempfile
import unittest
from pathlib import Path

from core.wallpaper import options


class SceneOptionsTests(unittest.TestCase):
    def test_roundtrip_and_renderer_arguments(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'state/options.json'
            settings = {'fullscreen': 'continue', 'battery': 'pause', 'post': 'disabled',
                        'shadows': 'low', 'volumetrics': 'high', 'msaa': 'x4'}
            options.save(path, settings)
            self.assertEqual(options.load(path), settings)
            self.assertEqual(options.arguments(options.load(path)), [
                '--no-fullscreen-pause', '--pause-on-battery', '--post-processing', 'disabled',
                '--shadows', 'low', '--volumetrics', 'high', '--msaa', 'x4'])

    def test_invalid_options_leave_previous_settings_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'options.json'
            options.save(path, {'shadows': 'low'})
            with self.assertRaises(ValueError):
                options.save(path, {'shadows': 'invalid'})
            self.assertEqual(options.load(path)['shadows'], 'low')
            with self.assertRaises(ValueError):
                options.save(path, {'unknown': 'value'})

    def test_defaults_do_not_add_renderer_flags(self):
        self.assertEqual(options.arguments({}), [])


if __name__ == '__main__':
    unittest.main()
