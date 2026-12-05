"""Offline tests for the backend. Run: python3 -m unittest discover tests"""
import ast
import asyncio
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")

# Stub the `decky` module that Decky Loader injects at runtime. Only names that
# exist in Decky's real module (decky_loader/plugin/imports/decky.py) belong here.
_tmp = tempfile.mkdtemp()
decky = types.ModuleType("decky")
decky.DECKY_PLUGIN_SETTINGS_DIR = _tmp
decky.logger = types.SimpleNamespace(info=print, error=print, warning=print)
sys.modules["decky"] = decky
sys.path.insert(0, ROOT)

import main  # noqa: E402

# Modules known to be inside Decky Loader's frozen Python: imported by Decky
# itself (see its backend/decky_loader and pyinstaller.spec hiddenimports).
# Anything else may be missing on a real device and stops the backend loading.
ALLOWED_IMPORTS = {
    "asyncio", "json", "os", "ssl", "sys", "platform", "typing", "urllib.parse",
    "logging", "time", "aiohttp", "certifi", "decky",
}


class ImportGuardTests(unittest.TestCase):
    def test_main_only_imports_modules_decky_bundles(self):
        tree = ast.parse(open(os.path.join(ROOT, "main.py"), encoding="utf-8").read())
        used = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                used.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                used.add(node.module)
        self.assertEqual(used - ALLOWED_IMPORTS, set(), "main.py imports modules Decky may not bundle")


class HardeningTests(unittest.TestCase):
    def test_rejects_non_web_urls(self):
        for url in ("file:///etc/passwd", "ftp://x/feed", "/etc/passwd"):
            with self.assertRaises(ValueError):
                asyncio.run(main._get(url))


@unittest.skipIf(main.aiohttp is None, "aiohttp not installed (pip install aiohttp certifi)")
class FetchTests(unittest.IsolatedAsyncioTestCase):
    """Exercise _get against a local HTTP server."""

    async def asyncSetUp(self):
        from aiohttp import web

        async def feed(_):
            return web.Response(body=b"<rss><channel><title>x</title></channel></rss>")

        async def big(_):
            return web.Response(body=b"x" * 2048)

        async def missing(_):
            return web.Response(status=404)

        app = web.Application()
        app.add_routes([web.get("/feed", feed), web.get("/big", big), web.get("/missing", missing)])
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"

    async def asyncTearDown(self):
        await self.runner.cleanup()

    async def test_fetch_feed_returns_text(self):
        p = main.Plugin()
        self.assertIn("<title>x</title>", await p.fetch_feed(f"{self.base}/feed"))

    async def test_size_cap(self):
        old = main.MAX_RESPONSE_BYTES
        main.MAX_RESPONSE_BYTES = 1024
        try:
            with self.assertRaises(ValueError):
                await main._get(f"{self.base}/big")
        finally:
            main.MAX_RESPONSE_BYTES = old

    async def test_http_errors_raise(self):
        with self.assertRaises(Exception):
            await main._get(f"{self.base}/missing")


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
        self.assertEqual(run(reloaded.get_progress(["g", "missing"])), {"g": 120})
        self.assertEqual(len(run(reloaded.get_subscriptions())), 1)
        self.assertNotIn("progress", run(reloaded.get_settings()))
        run(self.p.save_progress("g", 2))  # near start clears it
        self.assertNotIn("g", self.p.settings["progress"])
        self.assertEqual(run(self.p.unsubscribe("https://x/feed")), [])

    def test_settings_live_in_decky_plugin_settings_dir(self):
        self.assertTrue(self.p.settings_path.startswith(_tmp))

    def test_set_setting_guards(self):
        self.assertTrue(asyncio.run(self.p.set_setting("volume", 0.5)))
        self.assertFalse(asyncio.run(self.p.set_setting("progress", {})))
        self.assertFalse(asyncio.run(self.p.set_setting("bogus", 1)))


class EarlyCallTests(unittest.TestCase):
    def test_methods_work_before_main(self):
        p = main.Plugin()  # _main not awaited yet
        self.assertEqual(asyncio.run(p.get_settings())["country"], "us")
        diag = asyncio.run(p.get_diagnostics())
        self.assertEqual(diag["backend"], "ok")
        self.assertIn("importErrors", diag)


if __name__ == "__main__":
    unittest.main()
