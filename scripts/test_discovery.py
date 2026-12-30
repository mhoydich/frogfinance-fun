import json
import re
import xml.etree.ElementTree as ET
import unittest

import build_discovery as b


class Discovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.daily, cls.wire = b.editions("daily"), b.editions("wire")
        cls.map, cls.guide = b.sitemap(cls.daily, cls.wire), b.llms(cls.daily, cls.wire)

    def test_every_address_is_a_real_page_or_file(self):
        urls = re.findall(r"<loc>([^<]+)</loc>", self.map) + re.findall(r"\((https://frogfinance\.fun/[^)]*)\)", self.guide)
        self.assertGreater(len(urls), 20)
        for url in urls:
            path = url.removeprefix(b.SITE_URL + "/")
            self.assertTrue((b.ROOT / (path + "index.html" if path == "" or path.endswith("/") else path)).is_file(), url)

    def test_the_sitemap_has_every_edition_and_none_of_the_copies(self):
        for name, found in (("daily", self.daily), ("wire", self.wire)):
            self.assertTrue(found, name)
            for e in found:
                self.assertIn(f"<loc>{b.SITE_URL}/{name}/{e['date']}/</loc>", self.map)
        self.assertNotRegex(self.map, r"email\.html|share\.html")

    def test_the_guide_is_short_names_the_newest_editions_and_sells_nothing(self):
        self.assertLess(len(self.guide), 5000)
        self.assertIn("Not financial advice", self.guide)
        for found in (self.daily, self.wire):
            self.assertIn(b.day(found[0]["date"]), self.guide)
        self.assertNotRegex(self.guide.lower(), r"\b(rall(y|ied)|profit|gains?|undervalued|buy now)\b")

    def test_pages_have_one_address_and_readable_markup(self):
        urls = [e.text for e in ET.fromstring(self.map).findall("{*}url/{*}loc")]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn(b.SITE_URL + "/crowd/", urls)
        for url in urls:
            self.assertTrue(url.endswith("/"), url)
            page = (b.ROOT / url.removeprefix(b.SITE_URL + "/") / "index.html").read_text(encoding="utf-8")
            self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]+)"', page), [url])
            self.assertEqual(re.findall(r'property="og:url" content="([^"]+)"', page), [url])
            self.assertNotIn('content="noindex"', page)
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            self.assertTrue(blocks, url)
            for block in blocks:
                json.loads(block)

    def test_crowd_is_a_dated_estimate_and_both_press_cards_stay_out(self):
        date = json.loads((b.ROOT / "crowd/data.json").read_text())["date"]
        page = (b.ROOT / "crowd/index.html").read_text(encoding="utf-8")
        self.assertIn(f'property="article:published_time" content="{date}"', page)
        self.assertIn('"datePublished": "' + date + '"', page)
        self.assertIn("/crowd/data.json", self.guide)
        self.assertIn("estimate", self.guide)
        for folder in ("crowd", "return"):
            self.assertIn('content="noindex"', (b.ROOT / folder / "share.html").read_text())

    def test_edition_templates_match_the_saved_heads(self):
        import build_daily
        import build_wire

        for name, module, render in (("daily", build_daily, build_daily.render_web_daily),
                                      ("wire", build_wire, build_wire.render_web_wire)):
            folder = b.ROOT / name / "2026-12-29"
            data = json.loads((folder / "data.json").read_text())
            expected = (folder / "index.html").read_text().split("<style>")[0]
            self.assertEqual(render(data).split("<style>")[0], expected)
            canonical = f'<link rel="canonical" href="{b.SITE_URL}/{name}/{data["date"]}/">'
            self.assertIn(canonical, module.render_email_html(data))
            self.assertIn(canonical, (folder / "email.html").read_text())

    def test_robots_lets_everybody_in(self):
        self.assertIn("User-agent: *\nAllow: /\n", b.ROBOTS)
        self.assertNotIn("Disallow", b.ROBOTS)


if __name__ == "__main__":
    unittest.main()
