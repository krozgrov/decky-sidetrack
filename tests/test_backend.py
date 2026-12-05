"""Offline tests for the backend. Run: python3 -m unittest discover tests"""
import asyncio
import os
import sys
import tempfile
import types
import unittest

# Stub the `decky` module that Decky Loader injects at runtime.
_tmp = tempfile.mkdtemp()
decky = types.ModuleType("decky")
decky.DECKY_SETTINGS_DIR = _tmp
decky.logger = types.SimpleNamespace(info=print, error=print, warning=print)
sys.modules["decky"] = decky
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main  # noqa: E402

FEED = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel>
  <title>Test Show</title>
  <itunes:author>Someone</itunes:author>
  <itunes:image href="https://example.com/show.jpg"/>
  <description>&lt;p&gt;A <b>great</b> show&lt;/p&gt;</description>
  <item>
    <title>Episode 2</title>
    <guid>ep-2</guid>
    <pubDate>Tue, 01 Dec 2026 10:00:00 +0000</pubDate>
    <itunes:duration>1:02:03</itunes:duration>
    <enclosure url="https://example.com/2.mp3" type="audio/mpeg" length="1"/>
  </item>
  <item>
    <title>No audio</title>
  </item>
  <item>
    <title>Episode 1</title>
    <itunes:duration>754</itunes:duration>
    <itunes:image href="https://example.com/ep1.jpg"/>
    <enclosure url="https://example.com/1.mp3" type="audio/mpeg" length="1"/>
  </item>
</channel>
</rss>"""


class ParseTests(unittest.TestCase):
    def test_duration(self):
        self.assertEqual(main._parse_duration("1:02:03"), 3723)
        self.assertEqual(main._parse_duration("12:34"), 754)
        self.assertEqual(main._parse_duration("754"), 754)
        self.assertEqual(main._parse_duration("abc"), 0)
        self.assertEqual(main._parse_duration(None), 0)

    def test_feed(self):
        feed = main.parse_feed(FEED)
        self.assertEqual(feed["title"], "Test Show")
        self.assertEqual(feed["artwork"], "https://example.com/show.jpg")
        self.assertEqual(feed["description"], "A great show")
        self.assertEqual(len(feed["episodes"]), 2)  # item without enclosure skipped
        e2, e1 = feed["episodes"]
        self.assertEqual(e2["guid"], "ep-2")
        self.assertEqual(e2["duration"], 3723)
        self.assertGreater(e2["published"], 0)
        self.assertEqual(e2["artwork"], "https://example.com/show.jpg")
        self.assertEqual(e1["guid"], "https://example.com/1.mp3")  # falls back to URL
        self.assertEqual(e1["artwork"], "https://example.com/ep1.jpg")


class HardeningTests(unittest.TestCase):
    def test_rejects_non_web_urls(self):
        for url in ("file:///etc/passwd", "ftp://x/feed", "/etc/passwd"):
            with self.assertRaises(ValueError):
                main._http_get(url)

    def test_rejects_entity_expansion(self):
        bomb = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">]>
<rss><channel><title>&lol2;</title></channel></rss>"""
        with self.assertRaises(ValueError):
            main.parse_feed(bomb)


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.p = main.Plugin()
        asyncio.run(self.p._main())

    def test_subscriptions_and_progress(self):
        pod = {"collectionId": 1, "title": "T", "artist": "A", "artwork": "", "feedUrl": "https://x/feed"}
        run = asyncio.run
        self.assertEqual(len(run(self.p.subscribe(pod))), 1)
        self.assertEqual(len(run(self.p.subscribe(pod))), 1)  # no duplicates
        run(self.p.save_progress("g", 120.7))
        reloaded = main.Plugin()
        run(reloaded._main())
        self.assertEqual(reloaded.settings["progress"]["g"], 120)
        self.assertEqual(len(run(reloaded.get_subscriptions())), 1)
        self.assertNotIn("progress", run(reloaded.get_settings()))
        run(self.p.save_progress("g", 2))  # near start clears it
        self.assertNotIn("g", self.p.settings["progress"])
        self.assertEqual(run(self.p.unsubscribe("https://x/feed")), [])

    def test_set_setting_guards(self):
        self.assertTrue(asyncio.run(self.p.set_setting("volume", 0.5)))
        self.assertFalse(asyncio.run(self.p.set_setting("progress", {})))
        self.assertFalse(asyncio.run(self.p.set_setting("bogus", 1)))


class EarlyCallTests(unittest.TestCase):
    def test_methods_work_before_main(self):
        p = main.Plugin()  # _main not awaited yet
        settings = asyncio.run(p.get_settings())
        self.assertEqual(settings["country"], "us")
        self.assertIn("python", asyncio.run(p.get_diagnostics()))


if __name__ == "__main__":
    unittest.main()
