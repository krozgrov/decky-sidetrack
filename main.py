"""Backend for the Apple Music & Podcasts Decky plugin.

Deliberately small: it only stores what must survive a reboot (settings,
podcast library, resume positions) in Decky's per-plugin settings directory.

Everything else happens in the UI:
  * Apple web requests go through Decky's own `fetchNoCors` (src/lib/apple.ts)
  * podcast RSS is parsed with the browser's XML parser (src/lib/feed.ts)
  * audio plays in the Steam client (src/lib/player.ts)

IMPORTANT: Decky runs this file inside its own frozen (PyInstaller) Python, which
only contains the standard-library modules Decky itself uses. Importing anything
else stops the backend from starting. tests/test_backend.py enforces an allowlist.
"""

import json
import os
from typing import Any

import decky  # provided by Decky Loader at runtime

DEFAULT_SETTINGS: dict[str, Any] = {
    "country": "us",
    "subscriptions": [],  # [{collectionId, title, artist, artwork, feedUrl}]
    "progress": {},  # {episodeGuid: seconds}
    "volume": 0.8,
    "playbackRate": 1.0,
    "musicDeveloperToken": "",
    "musicUserToken": "",
}
MAX_PROGRESS_ENTRIES = 500


class Plugin:
    settings: dict[str, Any]
    settings_path: str

    # ---------- lifecycle ----------
    def _ensure(self):
        """Load settings on first use, in case the UI calls in before _main has run."""
        if getattr(self, "settings_path", None):
            return
        self.settings_path = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
        self.settings = dict(DEFAULT_SETTINGS)
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                self.settings.update(json.load(f))
        except FileNotFoundError:
            pass
        except Exception as e:  # corrupt file: keep defaults
            decky.logger.error(f"Failed to read settings: {e}")

    async def _main(self):
        self._ensure()
        decky.logger.info("Apple Music & Podcasts backend loaded")

    async def _unload(self):
        if getattr(self, "settings_path", None):
            self._save()
        decky.logger.info("Apple Music & Podcasts backend unloaded")

    async def _uninstall(self):
        pass

    def _save(self):
        os.makedirs(os.path.dirname(self.settings_path), exist_ok=True)
        tmp = self.settings_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.settings, f)
        os.replace(tmp, self.settings_path)

    # ---------- settings ----------
    async def get_settings(self) -> dict[str, Any]:
        self._ensure()
        # never hand the full progress map to the UI; it can grow large
        return {k: v for k, v in self.settings.items() if k != "progress"}

    async def set_setting(self, key: str, value: Any) -> bool:
        self._ensure()
        if key not in DEFAULT_SETTINGS or key in ("progress", "subscriptions"):
            return False
        self.settings[key] = value
        self._save()
        return True

    # ---------- podcast library ----------
    async def get_subscriptions(self) -> list[dict[str, Any]]:
        self._ensure()
        return self.settings.get("subscriptions", [])

    async def subscribe(self, podcast: dict[str, Any]) -> list[dict[str, Any]]:
        self._ensure()
        subs = [s for s in self.settings["subscriptions"] if s.get("feedUrl") != podcast.get("feedUrl")]
        subs.insert(0, podcast)
        self.settings["subscriptions"] = subs
        self._save()
        return subs

    async def unsubscribe(self, feed_url: str) -> list[dict[str, Any]]:
        self._ensure()
        self.settings["subscriptions"] = [
            s for s in self.settings["subscriptions"] if s.get("feedUrl") != feed_url
        ]
        self._save()
        return self.settings["subscriptions"]

    # ---------- resume positions ----------
    async def get_progress(self, guids: list[str]) -> dict[str, int]:
        self._ensure()
        progress = self.settings.get("progress", {})
        return {g: progress[g] for g in guids if g in progress}

    async def save_progress(self, guid: str, seconds: float) -> bool:
        self._ensure()
        progress = self.settings.setdefault("progress", {})
        if seconds <= 5:
            progress.pop(guid, None)
        else:
            progress[guid] = int(seconds)
        if len(progress) > MAX_PROGRESS_ENTRIES:  # keep the file small
            for k in list(progress)[: len(progress) - MAX_PROGRESS_ENTRIES]:
                del progress[k]
        self._save()
        return True

    # ---------- diagnostics ----------
    async def get_diagnostics(self) -> dict[str, Any]:
        """Shown in the Settings tab so on-device problems can be reported."""
        import platform
        import sys

        self._ensure()
        return {
            "backend": "ok",
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "settingsPath": self.settings_path,
        }
