import tempfile
import unittest

from core.wallpaper.optimize import NoVideo, video_region


def integer(value):
    return value.to_bytes(4, "little")


def package(*videos):
    table = integer(8) + b"PKGV0023" + integer(len(videos))
    payload = b""
    for video in videos:
        texture = b"TEXV0005\0TEXI0001\0" + integer(len(video)) + video
        table += integer(5) + b"a.tex" + integer(len(payload)) + integer(len(texture))
        payload += texture
    return table + payload


class SceneVideoTests(unittest.TestCase):
    clip = b"\0\0\0\x14ftypisom12345678"

    def test_extract_only_the_video_payload(self):
        with tempfile.TemporaryFile() as stream:
            stream.write(package(b"still", self.clip, b"other texture"))
            stream.seek(0)
            start, size = video_region(stream)
            stream.seek(start)
            self.assertEqual(stream.read(size), self.clip)

    def test_reject_ambiguous_missing_and_truncated_data(self):
        for data in (package(self.clip, self.clip), package(b"still"),
                     package(self.clip)[:-1], b"bad", package() + self.clip):
            with self.subTest(size=len(data)), tempfile.TemporaryFile() as stream:
                stream.write(data)
                stream.seek(0)
                with self.assertRaises(NoVideo):
                    video_region(stream)
