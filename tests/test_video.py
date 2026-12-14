import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core.wallpaper.video import prepare_video


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg and ffprobe required')
class VideoPreparationTests(unittest.TestCase):
    def test_video_is_scaled_capped_and_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / 'original.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x240:rate=30',
                            '-t', '1', '-c:v', 'libx264', '-y', str(original)], check=True)
            state = root / 'state'
            state.mkdir()
            (state / 'render-settings.json').write_text(json.dumps({'fps': 15, 'quality': 'half'}))
            target = Path(prepare_video(original, state))
            info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                '-show_entries', 'stream=width,height,avg_frame_rate', '-of', 'json', str(target)]))['streams'][0]
            self.assertEqual((info['width'], info['height'], info['avg_frame_rate']), (160, 120, '15/1'))
            self.assertNotEqual(target, original)
            self.assertEqual(prepare_video(original, state), str(target))
            self.assertTrue(original.exists())

    def test_video_is_unchanged_without_settings(self):
        self.assertEqual(prepare_video('/not/read', Path('/nonexistent/steam-wallpaper-test')), '/not/read')
