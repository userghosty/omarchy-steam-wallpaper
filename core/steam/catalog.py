"""Read the public Wallpaper Engine listings without Steam credentials."""

import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlsplit
from core.constants import APP_ID

STEAM_HOST = "steamcommunity.com"
THUMB_HOSTS = {"images.steamusercontent.com", "steamuserimages-a.akamaihd.net"}
MAX_PAGE_BYTES = 3_000_000


class WorkshopPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = {}
        self.item_id = None
        self.title = []
        self.has_search = False
        self.item_links = 0

    def handle_starttag(self, tag, attrs):
        if tag not in {"a", "img", "input"}:
            return
        attrs = dict(attrs)
        if tag == "input":
            if attrs.get("name") == "SearchInput":
                self.has_search = True
            return
        if tag == "a":
            self.item_id = None
            self.title = []
            href = urlsplit(attrs.get("href") or "")
            if href.path.rstrip("/") in {"/sharedfiles/filedetails", "/workshop/filedetails"}:
                self.item_links += 1
            ids = parse_qs(href.query).get("id", [])
            if (
                href.scheme == "https"
                and href.netloc == STEAM_HOST
                and href.path.rstrip("/") == "/sharedfiles/filedetails"
                and len(ids) == 1
                and re.fullmatch(r"[0-9]{1,20}", ids[0])
            ):
                self.item_id = ids[0]
                self.items.setdefault(self.item_id, {"workshopId": self.item_id})
        elif self.item_id:
            src = urlsplit(attrs.get("src") or "")
            if src.scheme == "https" and src.netloc in THUMB_HOSTS and len(src.path) <= 500:
                query = urlencode({"imw": 480, "ima": "fit", "impolicy": "Letterbox"})
                self.items[self.item_id]["thumb"] = src._replace(query=query, fragment="").geturl()

    def handle_data(self, data):
        if self.item_id and len(self.title) < 20:
            self.title.append(data[:240])

    def handle_endtag(self, tag):
        if tag == "a" and self.item_id:
            title = " ".join("".join(self.title).split())[:180]
            if title:
                self.items[self.item_id]["title"] = title
            self.item_id = None

    def wallpapers(self):
        rows = [item for item in self.items.values() if item.get("title") and item.get("thumb")][:40]
        if not self.has_search or (self.item_links and not rows):
            raise ValueError("Unexpected Steam Workshop page layout")
        return rows


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    query = args[0].strip()[:100] if args else ""
    page = min(100, max(1, int(args[1]))) if len(args) > 1 else 1
    kind = args[2] if len(args) > 2 else "all"
    rating = args[3] if len(args) > 3 else "all"
    kinds = {"all": None, "scene": "Scene", "video": "Video"}
    ratings = {"all": None, "everyone": "Everyone", "questionable": "Questionable", "mature": "Mature"}
    genre = args[4] if len(args) > 4 else "all"
    resolution = args[5] if len(args) > 5 else "all"
    genres = {"all", "Anime", "Nature", "Cyberpunk", "Game", "Landscape", "Fantasy", "Abstract", "Animal", "Music", "Sci-Fi", "Relaxing", "Pixel art"}
    sort = args[6] if len(args) > 6 else "week"
    sorts = {"day": 1, "week": 7, "month": 30, "year": 365, "recent": None}
    if sort not in sorts:
        raise ValueError("Invalid catalog sort")
    resolutions = {"all", "1280 x 720", "1920 x 1080", "2560 x 1440", "3840 x 2160", "2560 x 1080", "3440 x 1440", "1080 x 1920", "Dynamic resolution"}
    if kind not in kinds or rating not in ratings or genre not in genres or resolution not in resolutions:
        raise ValueError("Invalid catalog filter")
    params = {
        "appid": APP_ID,
        "section": "readytouseitems",
        "browsesort": "mostrecent" if sort == "recent" else "trend",
        "searchtext": query,
        "p": page,
    }
    if sort != "recent":
        params["days"] = sorts[sort]
    tags = [tag for tag in (kinds[kind], ratings[rating], None if genre == "all" else genre,
                            None if resolution == "all" else resolution) if tag]
    for index, tag in enumerate(tags):
        params[f"requiredtags[{index}]"] = tag
    params = urlencode(params)
    html = subprocess.check_output(
        [
            "curl", "--fail", "--silent", "--show-error", "--compressed",
            "--proto", "=https", "--max-time", "12", "--max-filesize", str(MAX_PAGE_BYTES),
            f"https://{STEAM_HOST}/workshop/browse/?{params}",
        ],
        timeout=14,
    )
    if APP_ID.encode() not in html:
        raise ValueError("Unexpected Steam Workshop response")
    parser = WorkshopPage()
    parser.feed(html.decode("utf-8", errors="replace"))
    rows = parser.wallpapers()
    if any(not item.get("title") or not item.get("thumb") for item in parser.items.values()):
        print("CATALOG_PARTIAL", file=sys.stderr)
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
