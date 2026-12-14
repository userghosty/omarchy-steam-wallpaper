import contextlib
import io
import json
import subprocess
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from core.steam import catalog


SEARCH = '<input name="SearchInput">'


def item(item_id, title, thumbnail="https://images.steamusercontent.com/preview.jpg"):
    return (f'<a href="https://steamcommunity.com/sharedfiles/filedetails/?id={item_id}">'
            f'<img src="{thumbnail}">{title}</a>')


class CatalogTests(unittest.TestCase):
    def parse(self, html):
        parser = catalog.WorkshopPage()
        parser.feed(html)
        return parser.wallpapers()

    def test_unicode_html_entities_and_duplicate_id(self):
        rows = self.parse(SEARCH + item("123", "Мику &amp; море") + item("123", "Мику &amp; море"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Мику & море")
        self.assertEqual(rows[0]["workshopId"], "123")
        self.assertIn("images.steamusercontent.com", rows[0]["thumb"])

    def test_empty_result_is_not_an_error(self):
        self.assertEqual(self.parse(SEARCH), [])

    def test_unexpected_page_or_untrusted_thumbnail_is_an_error(self):
        with self.assertRaises(ValueError):
            self.parse("<html>431960</html>")
        with self.assertRaises(ValueError):
            self.parse(SEARCH + item("123", "Test", "https://example.com/image.jpg"))

    def test_catalog_command_returns_json_and_limits_page(self):
        html = ("431960" + SEARCH + item("123", "Test")).encode()
        out = io.StringIO()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html) as fetch, contextlib.redirect_stdout(out):
            catalog.main(["miku", "200"])
        self.assertEqual(json.loads(out.getvalue())[0]["title"], "Test")
        self.assertIn("p=100", fetch.call_args.args[0][-1])

    def test_catalog_command_defaults_to_first_trending_page(self):
        html = ("431960" + SEARCH).encode()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html) as fetch, \
             contextlib.redirect_stdout(io.StringIO()):
            catalog.main([])
        url = fetch.call_args.args[0][-1]
        self.assertIn("browsesort=trend", url)
        self.assertIn("p=1", url)

    def test_filters_are_combined_with_search_and_page(self):
        html = ("431960" + SEARCH).encode()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html) as fetch, \
             contextlib.redirect_stdout(io.StringIO()):
            catalog.main(["forest", "2", "video", "everyone"])
        params = parse_qs(urlsplit(fetch.call_args.args[0][-1]).query)
        self.assertEqual(params["requiredtags[0]"], ["Video"])
        self.assertEqual(params["requiredtags[1]"], ["Everyone"])
        self.assertEqual(params["searchtext"], ["forest"])
        self.assertEqual(params["p"], ["2"])

    def test_genre_and_resolution_combine_with_existing_filters(self):
        html = ("431960" + SEARCH).encode()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html) as fetch, \
             contextlib.redirect_stdout(io.StringIO()):
            catalog.main(["forest", "2", "scene", "everyone", "Anime", "1920 x 1080"])
        params = parse_qs(urlsplit(fetch.call_args.args[0][-1]).query)
        self.assertEqual([params[f"requiredtags[{i}]"][0] for i in range(4)],
                         ["Scene", "Everyone", "Anime", "1920 x 1080"])
        self.assertEqual(params["p"], ["2"])

    def test_sort_options_preserve_search_and_filters(self):
        html = ("431960" + SEARCH).encode()
        for selected, expected_sort, days in (("day", "trend", "1"), ("week", "trend", "7"),
                                               ("month", "trend", "30"), ("year", "trend", "365"),
                                               ("recent", "mostrecent", None)):
            with self.subTest(sort=selected), patch("core.steam.catalog.subprocess.check_output", return_value=html) as fetch, contextlib.redirect_stdout(io.StringIO()):
                catalog.main(["forest", "2", "scene", "everyone", "Nature", "all", selected])
                params = parse_qs(urlsplit(fetch.call_args.args[0][-1]).query)
                self.assertEqual(params["browsesort"], [expected_sort])
                self.assertEqual(params.get("days"), [days] if days else None)
                self.assertEqual(params["searchtext"], ["forest"])
                self.assertEqual(params["requiredtags[2]"], ["Nature"])
                self.assertEqual(params["p"], ["2"])

    def test_invalid_sort_is_rejected(self):
        with patch("core.steam.catalog.subprocess.check_output") as fetch:
            with self.assertRaises(ValueError):
                catalog.main(["", "1", "all", "all", "all", "all", "invalid"])
            fetch.assert_not_called()

    def test_unknown_genre_or_resolution_is_rejected(self):
        with patch("core.steam.catalog.subprocess.check_output") as fetch:
            for args in (["", "1", "all", "all", "unknown", "all"],
                         ["", "1", "all", "all", "all", "unknown"]):
                with self.assertRaises(ValueError):
                    catalog.main(args)
        fetch.assert_not_called()

    def test_invalid_filter_is_rejected_before_fetch(self):
        with patch("core.steam.catalog.subprocess.check_output") as fetch:
            with self.assertRaises(ValueError):
                catalog.main(["", "1", "scene", "invalid"])
        fetch.assert_not_called()

    def test_network_failure_is_not_an_empty_result(self):
        for error in (subprocess.CalledProcessError(22, "curl"), subprocess.TimeoutExpired("curl", 14)):
            with self.subTest(error=type(error).__name__), \
                 patch("core.steam.catalog.subprocess.check_output", side_effect=error):
                with self.assertRaises(type(error)):
                    catalog.main(["miku", "1"])

    def test_partial_catalog_keeps_valid_rows_and_emits_warning(self):
        html = ("431960" + SEARCH + item("123", "Good")
                + item("456", "Missing image", "https://example.com/image.jpg")).encode()
        out, err = io.StringIO(), io.StringIO()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            catalog.main(["miku", "1"])
        self.assertEqual([row["workshopId"] for row in json.loads(out.getvalue())], ["123"])
        self.assertEqual(err.getvalue().strip(), "CATALOG_PARTIAL")

    def test_complete_catalog_does_not_emit_warning(self):
        html = ("431960" + SEARCH + item("123", "Good")).encode()
        err = io.StringIO()
        with patch("core.steam.catalog.subprocess.check_output", return_value=html), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            catalog.main(["miku", "1"])
        self.assertEqual(err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
