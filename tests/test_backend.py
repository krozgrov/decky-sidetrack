"""Offline tests for the backend. Run: python3 -m unittest discover tests"""
import ast
import asyncio
import json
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
EMITTED = []


async def _emit(event, *args):
    EMITTED.append((event, args))


decky.emit = _emit
sys.modules["decky"] = decky
sys.path.insert(0, ROOT)

import main  # noqa: E402

# Modules known to be inside Decky Loader's frozen Python: imported by Decky
# itself (see its backend/decky_loader and pyinstaller.spec hiddenimports).
# Anything else may be missing on a real device and stops the backend loading.
# socket: asyncio can't work without it, so it is always in the bundle.
ALLOWED_IMPORTS = {"asyncio", "json", "os", "socket", "sys", "platform", "time", "typing", "decky"}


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
            "save_progress": ["a", 30.5, {"title": "E", "url": "https://x/a.mp3", "duration": 600}],
            "get_continue_listening": [],
            "get_diagnostics": [],
            "start_phone_signin": [],
            "cancel_phone_signin": [],
        }
        public = {n for n in dir(main.Plugin) if not n.startswith("_") and callable(getattr(main.Plugin, n))}
        self.assertEqual(public, set(calls), "update this test when adding backend methods")
        async def run_all():
            for name, args in calls.items():
                args = json.loads(json.dumps(args))
                json.dumps(await getattr(p, name)(*args))

        asyncio.run(run_all())


class PhoneSigninTests(FreshSettingsDir, unittest.IsolatedAsyncioTestCase):
    """The pairing endpoint, over real sockets."""

    async def asyncSetUp(self):
        EMITTED.clear()
        self.p = main.Plugin()
        self.info = await self.p.start_phone_signin()
        host, port = self.info["deckUrl"].removeprefix("http://").split(":")
        self.addr = (host, int(port))

    async def asyncTearDown(self):
        await self.p.cancel_phone_signin()

    async def request(self, raw: bytes) -> tuple[int, bytes]:
        reader, writer = await asyncio.open_connection(*self.addr)
        writer.write(raw)
        await writer.drain()
        data = await reader.read()
        writer.close()
        head, _, body = data.partition(b"\r\n\r\n")
        return int(head.split(b" ")[1]), body

    async def post_pair(self, payload: dict) -> tuple[int, dict]:
        import json

        body = json.dumps(payload).encode()
        status, out = await self.request(
            b"POST /pair HTTP/1.1\r\nHost: deck\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(body)}\r\n\r\n".encode() + body
        )
        return status, json.loads(out)

    async def test_returns_lan_url_and_one_time_code(self):
        self.assertTrue(self.info["deckUrl"].startswith("http://"))
        self.assertEqual(len(self.info["code"]), 32)
        self.assertEqual(self.info["expiresIn"], main.PAIRING_TTL_SECONDS)

    async def test_callback_page_served(self):
        status, body = await self.request(b"GET /callback HTTP/1.1\r\nHost: deck\r\n\r\n")
        self.assertEqual(status, 200)
        self.assertIn(b"/pair", body)

    async def test_unknown_path_404(self):
        status, _ = await self.request(b"GET /settings.json HTTP/1.1\r\nHost: deck\r\n\r\n")
        self.assertEqual(status, 404)

    async def test_wrong_code_rejected_and_nothing_saved(self):
        status, out = await self.post_pair({"code": "0" * 32, "token": "stolen"})
        self.assertEqual(status, 403)
        self.assertFalse(out["ok"])
        self.assertEqual(self.p.settings["musicUserToken"], "")
        self.assertEqual(EMITTED, [])

    async def test_right_code_saves_token_emits_and_closes(self):
        status, out = await self.post_pair({"code": self.info["code"], "token": "user-token-123"})
        self.assertEqual((status, out["ok"]), (200, True))
        self.assertEqual(self.p.settings["musicUserToken"], "user-token-123")
        reloaded = main.Plugin()
        self.assertEqual((await reloaded.get_settings())["musicUserToken"], "user-token-123")
        await asyncio.sleep(0.05)
        self.assertEqual(EMITTED, [("phone_signin", ({"ok": True},))])
        with self.assertRaises(OSError):  # single use: endpoint is gone
            await asyncio.open_connection(*self.addr)

    async def test_expired_code_rejected(self):
        self.p._pair_expires = 0
        status, out = await self.post_pair({"code": self.info["code"], "token": "late"})
        self.assertEqual(status, 410)
        self.assertEqual(self.p.settings["musicUserToken"], "")

    async def test_missing_token_rejected(self):
        status, _ = await self.post_pair({"code": self.info["code"], "token": ""})
        self.assertEqual(status, 400)

    async def test_oversized_body_rejected(self):
        status, _ = await self.request(
            b"POST /pair HTTP/1.1\r\nHost: deck\r\nContent-Length: 999999\r\n\r\n"
        )
        self.assertEqual(status, 400)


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

    def test_continue_listening(self):
        run = asyncio.run
        meta = {"title": "Ep 1", "show": "Show", "artwork": "", "url": "https://x/1.mp3", "duration": 3600,
                "feedUrl": "https://x/feed", "evil": "dropped"}
        run(self.p.save_progress("e1", 600, meta))
        run(self.p.save_progress("e2", 100, {**meta, "title": "Ep 2", "url": "https://x/2.mp3"}))
        run(self.p.save_progress("e1", 700))  # a later save without meta keeps the details
        items = run(self.p.get_continue_listening())
        self.assertEqual([i["guid"] for i in items], ["e1", "e2"])  # most recent first
        self.assertEqual(items[0]["position"], 700)
        self.assertEqual(items[0]["title"], "Ep 1")
        self.assertNotIn("evil", items[0])
        self.assertNotIn("history", run(self.p.get_settings()))
        self.assertFalse(run(self.p.set_setting("history", {})))
        run(self.p.save_progress("e1", 3590))  # within 30 s of the end: finished
        self.assertEqual([i["guid"] for i in run(self.p.get_continue_listening())], ["e2"])
        self.assertNotIn("e1", self.p.settings["progress"])
        run(self.p.save_progress("e3", 50))  # no details known: resume only, not listed
        self.assertEqual(len(run(self.p.get_continue_listening())), 1)
        for i in range(40):
            run(self.p.save_progress(f"x{i}", 60, {**meta, "url": f"https://x/{i}.mp3"}))
        self.assertEqual(len(run(self.p.get_continue_listening())), main.MAX_HISTORY_ENTRIES)

    def test_settings_live_in_decky_plugin_settings_dir(self):
        self.assertTrue(self.p.settings_path.startswith(decky.DECKY_PLUGIN_SETTINGS_DIR))

    def test_set_setting_guards(self):
        self.assertTrue(asyncio.run(self.p.set_setting("volume", 0.5)))
        self.assertFalse(asyncio.run(self.p.set_setting("progress", {})))
        self.assertFalse(asyncio.run(self.p.set_setting("bogus", 1)))


class RenameMigrationTests(unittest.TestCase):
    def _import_from(self, folder, url):
        root = tempfile.mkdtemp()
        old = os.path.join(root, folder)
        os.makedirs(old)
        with open(os.path.join(old, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"musicUserToken": "kept", "signinPageUrl": url,
                       "subscriptions": [{"feedUrl": "https://x/f"}]}, f)
        decky.DECKY_PLUGIN_SETTINGS_DIR = os.path.join(root, "decky-sidetracks")
        p = main.Plugin()
        s = asyncio.run(p.get_settings())
        self.assertEqual(s["musicUserToken"], "kept")
        self.assertEqual(len(s["subscriptions"]), 1)
        self.assertEqual(s["signinPageUrl"], main.DEFAULT_SETTINGS["signinPageUrl"])
        self.assertIn("decky-sidetracks", s["signinPageUrl"])
        asyncio.run(p.save_progress("g", 60))  # first save writes the new folder
        self.assertTrue(os.path.exists(os.path.join(root, "decky-sidetracks", "settings.json")))

    def test_settings_from_every_old_plugin_folder_are_imported(self):
        for folder, url in zip(main.OLD_PLUGIN_FOLDERS, main.OLD_SIGNIN_PAGE_URLS):
            with self.subTest(folder=folder):
                self._import_from(folder, url)


class EarlyCallTests(FreshSettingsDir):
    def test_methods_work_before_main(self):
        p = main.Plugin()  # _main not awaited yet
        self.assertEqual(asyncio.run(p.get_settings())["country"], "us")
        diag = asyncio.run(p.get_diagnostics())
        self.assertEqual(diag["backend"], "ok")


if __name__ == "__main__":
    unittest.main()
