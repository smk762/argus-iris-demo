"""What search engines read. The build copies web/ into the deploy."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.robotparser import RobotFileParser

WEB = Path(__file__).parent.parent / "web"
HOME = "https://iris.dragonhound.dev/"


def test_the_page_has_one_canonical_url():
    page = (WEB / "index.html").read_text()
    assert page.count('rel="canonical"') == 1
    assert f'<link rel="canonical" href="{HOME}">' in page


def test_crawlers_are_allowed_and_the_sitemap_lists_the_page():
    robots = RobotFileParser()
    robots.parse((WEB / "robots.txt").read_text().splitlines())
    assert robots.can_fetch("Googlebot", HOME)
    assert robots.site_maps() == [f"{HOME}sitemap.xml"]
    locs = ET.parse(WEB / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
    assert [e.text for e in locs] == [HOME]
