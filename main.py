"""Backend for the Apple Music & Podcasts Decky plugin.

Responsibilities:
  * Apple Podcasts discovery (iTunes Search / Lookup API, Apple top charts)
  * Fetching podcast RSS feeds (parsed in the frontend with the browser's XML parser)
  * Persisting settings: subscriptions, resume positions, Apple Music tokens

Audio playback itself happens in the Steam client's frontend (an HTMLAudioElement
or MusicKit JS), which keeps playing while a game is running.

IMPORTANT: Decky runs this file inside its own frozen (PyInstaller) Python, which
only contains the standard-library modules Decky itself uses. Importing anything
else (xml.etree, email.utils, urllib.request, ...) makes the backend fail to start.
tests/test_backend.py checks every import against ALLOWED_IMPORTS.
"""

import json
import os
import ssl
import urllib.parse
from typing import Any

import decky  # provided by Decky Loader at runtime

# Decky's own HTTP stack, always present in its bundle. Guarded so that a missing
# module is reported in Diagnostics instead of stopping the backend from starting.
IMPORT_ERRORS: dict[str, str] = {}
try:
    import aiohttp
except Exception as e:  # pragma: no cover - depends on the host
    aiohttp = None  # type: ignore[assignment]
    IMPORT_ERRORS["aiohttp"] = f"{type(e).__name__}: {e}"
try:
    import certifi
except Exception as e:  # pragma: no cover
    certifi = None  # type: ignore[assignment]
    IMPORT_ERRORS["certifi"] = f"{type(e).__name__}: {e}"

USER_AGENT = "decky-apple-music/0.1 (+https://github.com/krozgrov/decky-apple-music)"
ITUNES_SEARCH = "https://itunes.apple.com/search"
ITUNES_LOOKUP = "https://itunes.apple.com/lookup"
APPLE_TOP_CHART = "https://rss.applemarketingtools.com/api/v2/{country}/podcasts/top/{limit}/podcasts.json"
MAX_RESPONSE_BYTES = 20 * 1024 * 1024  # large podcast feeds are a few MB
REQUEST_TIMEOUT = 20

DEFAULT_SETTINGS: dict[str, Any] = {
    "country": "us",
    "subscriptions": [],  # [{collectionId, title, artist, artwork, feedUrl}]
    "progress": {},  # {episodeGuid: seconds}
    "volume": 0.8,
    "playbackRate": 1.0,
    "musicDeveloperToken": "",
    "musicUserToken": "",
}

_CA_CANDIDATES = (
    "/etc/ssl/certs/ca-certificates.crt",  # SteamOS / Arch / Debian
    "/etc/pki/tls/certs/ca-bundle.crt",  # Fedora / Bazzite
    "/etc/ssl/cert.pem",
)


def _ssl_context() -> ssl.SSLContext:
    """Same approach as Decky itself: certifi's CA bundle, falling back to the system's."""
    if certifi is not None:
        try:
            return ssl.create_default_context(cafile=certifi.where())
        except Exception as e:
            IMPORT_ERRORS["certifi-bundle"] = f"{type(e).__name__}: {e}"
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) == 0:
        for path in _CA_CANDIDATES:
            if os.path.exists(path):
                ctx.load_verify_locations(cafile=path)
                break
    return ctx


_SSL = _ssl_context()


def _check_url(url: str) -> None:
    # Feed URLs come from the frontend, so only allow web URLs (no file:// etc.).
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {url!r}")


async def _get(url: str) -> bytes:
    _check_url(url)
    if aiohttp is None:
        raise RuntimeError(f"aiohttp unavailable: {IMPORT_ERRORS.get('aiohttp')}")
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
    async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": USER_AGENT}) as session:
        async with session.get(url, ssl=_SSL) as resp:
            resp.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    raise ValueError("Response too large")
                chunks.append(chunk)
            return b"".join(chunks)


async def _get_json(url: str) -> Any:
    return json.loads(await _get(url))


def _podcast_from_itunes(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "collectionId": r.get("collectionId"),
        "title": r.get("collectionName") or r.get("trackName", ""),
        "artist": r.get("artistName", ""),
        "artwork": r.get("artworkUrl600") or r.get("artworkUrl100", ""),
        "feedUrl": r.get("feedUrl", ""),
        "genre": r.get("primaryGenreName", ""),
    }


class Plugin:
    settings: dict[str, Any]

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

    # ---------- podcasts: discovery ----------
    async def search_podcasts(self, term: str, limit: int = 25) -> list[dict[str, Any]]:
        self._ensure()
        if not term.strip():
            return []
        q = urllib.parse.urlencode(
            {
                "media": "podcast",
                "entity": "podcast",
                "term": term,
                "limit": limit,
                "country": self.settings.get("country", "us"),
            }
        )
        data = await _get_json(f"{ITUNES_SEARCH}?{q}")
        return [_podcast_from_itunes(r) for r in data.get("results", []) if r.get("feedUrl")]

    async def top_podcasts(self, limit: int = 25) -> list[dict[str, Any]]:
        self._ensure()
        country = self.settings.get("country", "us")
        chart = await _get_json(APPLE_TOP_CHART.format(country=country, limit=limit))
        ids = [r["id"] for r in chart.get("feed", {}).get("results", [])]
        if not ids:
            return []
        q = urllib.parse.urlencode({"id": ",".join(ids), "entity": "podcast", "country": country})
        data = await _get_json(f"{ITUNES_LOOKUP}?{q}")
        by_id = {str(r.get("collectionId")): r for r in data.get("results", [])}
        return [_podcast_from_itunes(by_id[i]) for i in ids if i in by_id and by_id[i].get("feedUrl")]

    async def fetch_feed(self, feed_url: str) -> str:
        """Raw RSS text. Parsed in the frontend, which has a full XML parser."""
        self._ensure()
        data = await _get(feed_url)
        return data.decode("utf-8", errors="replace")

    async def get_progress(self, guids: list[str]) -> dict[str, int]:
        self._ensure()
        progress = self.settings.get("progress", {})
        return {g: progress[g] for g in guids if g in progress}

    # ---------- podcasts: library ----------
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

    async def save_progress(self, guid: str, seconds: float) -> bool:
        self._ensure()
        progress = self.settings.setdefault("progress", {})
        if seconds <= 5:
            progress.pop(guid, None)
        else:
            progress[guid] = int(seconds)
        # cap stored entries so the file stays small
        if len(progress) > 500:
            for k in list(progress)[: len(progress) - 500]:
                del progress[k]
        self._save()
        return True

    # ---------- Apple Music: catalog search without an account ----------
    async def search_songs(self, term: str, limit: int = 25) -> list[dict[str, Any]]:
        """iTunes Search for songs. Works with no Apple Music subscription and
        returns a 30-second preview URL, so the Music tab is useful out of the box."""
        self._ensure()
        if not term.strip():
            return []
        q = urllib.parse.urlencode(
            {
                "media": "music",
                "entity": "song",
                "term": term,
                "limit": limit,
                "country": self.settings.get("country", "us"),
            }
        )
        data = await _get_json(f"{ITUNES_SEARCH}?{q}")
        out = []
        for r in data.get("results", []):
            art = r.get("artworkUrl100", "")
            out.append(
                {
                    "id": str(r.get("trackId")),
                    "title": r.get("trackName", ""),
                    "artist": r.get("artistName", ""),
                    "album": r.get("collectionName", ""),
                    "artwork": art.replace("100x100", "300x300"),
                    "previewUrl": r.get("previewUrl", ""),
                    "duration": int(r.get("trackTimeMillis", 0) / 1000),
                }
            )
        return out

    # ---------- diagnostics ----------
    async def get_diagnostics(self) -> dict[str, Any]:
        """Shown in the Settings tab so on-device problems can be reported."""
        self._ensure()
        import platform
        import sys

        info: dict[str, Any] = {
            "backend": "ok",
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "settingsPath": self.settings_path,
            "caCerts": _SSL.cert_store_stats().get("x509_ca", 0),
            "importErrors": IMPORT_ERRORS,
        }
        try:
            await _get(f"{ITUNES_SEARCH}?term=test&media=podcast&limit=1")
            info["appleReachable"] = True
        except Exception as e:
            info["appleReachable"] = False
            info["appleError"] = f"{type(e).__name__}: {e}"
        return info
