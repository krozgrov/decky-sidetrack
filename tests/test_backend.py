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
ALLOWED_IMPORTS = {"json", "os", "sys", "platform", "typing", "decky"}


class FreshSettingsDir(unittest.TestCase):
    """Each test gets its own empty Decky settings directory."""

    def setUp(self):
        decky.DECKY_PLUGIN_SETTINGS_DIR = tempfile.mkdtemp()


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


class DeckyProtocolTests(FreshSettingsDir):
    """Call every public method the way Decky does: positional args decoded from
    JSON, and the result must survive json.dumps (Decky's socket response)."""

    def test_public_methods_return_json(self):
        import json

        p = main.Plugin()
        pod = {"collectionId": 1, "title": "T", "artist": "A", "artwork": "", "feedUrl": "https://x/f"}
        calls = {
            "get_settings": [],
            "set_setting": ["country", "gb"],
            "get_subscriptions": [],
            "subscribe": [pod],
            "unsubscribe": ["https://x/f"],
            "get_progress": [["a"]],
            "save_progress": ["a", 30.5],
            "get_diagnostics": [],
        }
        public = {n for n in dir(main.Plugin) if not n.startswith("_") and callable(getattr(main.Plugin, n))}
        self.assertEqual(public, set(calls), "update this test when adding backend methods")
        for name, args in calls.items():
            args = json.loads(json.dumps(args))
            json.dumps(asyncio.run(getattr(p, name)(*args)))


class PluginTests(FreshSettingsDir):
    def setUp(self):
        super().setUp()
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
        self.assertTrue(self.p.settings_path.startswith(decky.DECKY_PLUGIN_SETTINGS_DIR))

    def test_set_setting_guards(self):
        self.assertTrue(asyncio.run(self.p.set_setting("volume", 0.5)))
        self.assertFalse(asyncio.run(self.p.set_setting("progress", {})))
        self.assertFalse(asyncio.run(self.p.set_setting("bogus", 1)))


class EarlyCallTests(FreshSettingsDir):
    def test_methods_work_before_main(self):
        p = main.Plugin()  # _main not awaited yet
        self.assertEqual(asyncio.run(p.get_settings())["country"], "us")
        diag = asyncio.run(p.get_diagnostics())
        self.assertEqual(diag["backend"], "ok")


if __name__ == "__main__":
    unittest.main()
