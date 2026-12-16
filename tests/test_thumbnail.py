import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.steam import thumbnail


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.directory = Path(cache.name)
        env = patch.dict(os.environ, XDG_CACHE_HOME=cache.name)
        env.start()
        self.addCleanup(env.stop)
        self.url = "https://images.steamusercontent.com/ugc/123/?imw=480"

    @patch("core.steam.thumbnail.subprocess.check_output", return_value=b"GIF89atest")
    def test_seekable_cache_hit(self, request):
        uri = thumbnail.fetch(self.url)
        path, = self.directory.rglob("*.thumb")
        self.assertEqual(uri, path.as_uri())
        self.assertEqual(path.read_bytes(), b"GIF89atest")
        self.assertEqual(thumbnail.fetch(self.url), uri)
        request.assert_called_once()

    @patch("core.steam.thumbnail.subprocess.check_output", return_value=b"html")
    def test_invalid_images_and_addresses_are_not_cached(self, request):
        for url in ("file:///tmp/test.gif", "https://example.org/a", self.url):
            with self.assertRaises(ValueError):
                thumbnail.fetch(url)
        request.assert_called_once()
        self.assertFalse(list(self.directory.rglob("*.thumb")))

    @patch.object(thumbnail, "CACHE_BUDGET", 12)
    @patch("core.steam.thumbnail.subprocess.check_output", return_value=b"GIF89atest")
    def test_oldest_preview_is_evicted(self, request):
        thumbnail.fetch(self.url)
        newest = thumbnail.fetch(self.url + "&v=2")
        path, = self.directory.rglob("*.thumb")
        self.assertEqual(path.as_uri(), newest)
