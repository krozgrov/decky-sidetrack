"""Backend for the Apple Music & Podcasts Decky plugin.

Responsibilities:
  * Apple Podcasts discovery (iTunes Search / Lookup API, Apple top charts)
  * RSS feed fetching + parsing (episode audio is public, no DRM)
  * Persisting settings: subscriptions, resume positions, Apple Music tokens

Audio playback itself happens in the Steam client's frontend (an HTMLAudioElement
or MusicKit JS), which keeps playing while a game is running.
"""

import asyncio
import json
import os
import re
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any

import decky  # provided by Decky Loader at runtime

USER_AGENT = "decky-apple-music/0.1 (+https://github.com/krozgrov/decky-apple-music)"
ITUNES_SEARCH = "https://itunes.apple.com/search"
ITUNES_LOOKUP = "https://itunes.apple.com/lookup"
APPLE_TOP_CHART = "https://rss.applemarketingtools.com/api/v2/{country}/podcasts/top/{limit}/podcasts.json"

NS = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
}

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
    """Decky's bundled Python may not know where the system CA store lives."""
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) == 0:
        for path in _CA_CANDIDATES:
            if os.path.exists(path):
                ctx.load_verify_locations(cafile=path)
                break
    return ctx


_SSL = _ssl_context()


MAX_RESPONSE_BYTES = 20 * 1024 * 1024  # large podcast feeds are a few MB


def _http_get(url: str, timeout: float = 15.0) -> bytes:
    # Feed URLs come from the frontend, so only allow web URLs (no file:// etc.).
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {url!r}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - scheme checked above
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:  # noqa: S310
        data = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES:
        raise ValueError("Response too large")
    return data


async def _get(url: str) -> bytes:
    return await asyncio.to_thread(_http_get, url)


async def _get_json(url: str) -> Any:
    return json.loads(await _get(url))


def _strip_html(text: str | None, limit: int = 600) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _parse_duration(raw: str | None) -> int:
    """itunes:duration may be seconds, MM:SS or HH:MM:SS."""
    if not raw:
        return 0
    raw = raw.strip()
    try:
        parts = [int(float(p)) for p in raw.split(":")]
    except ValueError:
        return 0
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds


def _parse_date(raw: str | None) -> int:
    if not raw:
        return 0
    try:
        return int(parsedate_to_datetime(raw.strip()).timestamp())
    except (TypeError, ValueError):
        return 0


def _alltext(parent: ET.Element, path: str) -> str | None:
    """Like findtext, but keeps text nested in stray inline elements (<b>, <p>…)."""
    el = parent.find(path, NS)
    return "".join(el.itertext()) if el is not None else None


def parse_feed(xml_bytes: bytes, limit: int = 50) -> dict[str, Any]:
    # Feeds are untrusted. defusedxml isn't available in Decky's bundled Python,
    # so refuse DTDs outright: that blocks entity-expansion ("billion laughs")
    # and external-entity attacks. Real podcast feeds never need a DOCTYPE.
    if b"<!DOCTYPE" in xml_bytes[:4096].upper() or b"<!ENTITY" in xml_bytes.upper():
        raise ValueError("Feed contains a DTD, refusing to parse")
    root = ET.fromstring(xml_bytes)  # noqa: S314 - DTDs rejected above
    channel = root.find("channel")
    if channel is None:
        raise ValueError("Not an RSS podcast feed")

    channel_art = ""
    img = channel.find("itunes:image", NS)
    if img is not None:
        channel_art = img.get("href", "")
    elif channel.find("image/url") is not None:
        channel_art = channel.findtext("image/url", "")

    episodes = []
    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        if enclosure is None or not enclosure.get("url"):
            continue
        ep_img = item.find("itunes:image", NS)
        guid = item.findtext("guid") or enclosure.get("url")
        episodes.append(
            {
                "guid": guid.strip(),
                "title": (item.findtext("title") or "Untitled").strip(),
                "url": enclosure.get("url"),
                "mime": enclosure.get("type", "audio/mpeg"),
                "published": _parse_date(item.findtext("pubDate")),
                "duration": _parse_duration(item.findtext("itunes:duration", None, NS)),
                "description": _strip_html(
                    _alltext(item, "itunes:summary") or _alltext(item, "description")
                ),
                "artwork": ep_img.get("href", "") if ep_img is not None else channel_art,
            }
        )
        if len(episodes) >= limit:
            break

    return {
        "title": (channel.findtext("title") or "").strip(),
        "author": (channel.findtext("itunes:author", None, NS) or "").strip(),
        "artwork": channel_art,
        "description": _strip_html(_alltext(channel, "description")),
        "episodes": episodes,
    }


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
        self.settings_path = os.path.join(decky.DECKY_SETTINGS_DIR, "settings.json")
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

    async def get_episodes(self, feed_url: str, limit: int = 50) -> dict[str, Any]:
        self._ensure()
        feed = parse_feed(await _get(feed_url), limit)
        progress = self.settings.get("progress", {})
        for ep in feed["episodes"]:
            ep["position"] = progress.get(ep["guid"], 0)
        return feed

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
        }
        try:
            await _get(f"{ITUNES_SEARCH}?term=test&media=podcast&limit=1")
            info["appleReachable"] = True
        except Exception as e:
            info["appleReachable"] = False
            info["appleError"] = f"{type(e).__name__}: {e}"
        return info
