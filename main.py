"""Backend for SideTracks, a Decky plugin for Apple Music and Apple Podcasts.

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

import asyncio
import json
import os
import socket  # always present: asyncio itself depends on it
import time
from typing import Any

import decky  # provided by Decky Loader at runtime

DEFAULT_SETTINGS: dict[str, Any] = {
    "country": "us",
    # HTTPS page the phone opens; see site/signin and docs/DECKY_PLATFORM_NOTES.md
    "signinPageUrl": "https://krozgrov.github.io/decky-sidetracks/signin/",
    "subscriptions": [],  # [{collectionId, title, artist, artwork, feedUrl}]
    "progress": {},  # {episodeGuid: seconds}
    "history": {},  # {episodeGuid: {title, show, artwork, url, duration, feedUrl, position, updated}}
    "volume": 0.8,
    "playbackRate": 1.0,
    "musicDeveloperToken": "",
    "musicUserToken": "",
}
# Earlier names of the plugin, newest first: settings are imported from the first one found.
OLD_PLUGIN_FOLDERS = ("decky-sidetrack", "decky-apple-music")
OLD_SIGNIN_PAGE_URLS = (
    "https://krozgrov.github.io/decky-sidetrack/signin/",
    "https://krozgrov.github.io/decky-apple-music/signin/",
)
MAX_PROGRESS_ENTRIES = 500
MAX_HISTORY_ENTRIES = 30
FINISHED_WITHIN_SECONDS = 30  # this close to the end counts as finished (5% for short audio)
HISTORY_FIELDS = ("title", "show", "artwork", "url", "duration", "feedUrl")
PRIVATE_KEYS = ("progress", "history")

# ---------- phone sign-in (QR pairing) ----------
# The Deck opens a short-lived HTTP endpoint on the local network. The phone's
# sign-in page (HTTPS, see site/signin) runs Apple's MusicKit sign-in, then
# navigates to http://<deck>/callback#code=..&token=.. ; that page posts the token
# back to /pair on the same origin. One-time secret, single use, 5-minute expiry.
PAIRING_TTL_SECONDS = 300
MAX_REQUEST_BYTES = 16 * 1024

CALLBACK_PAGE = b"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SideTracks</title>
<style>body{font-family:system-ui,sans-serif;background:#111;color:#eee;display:grid;place-items:center;
min-height:90vh;margin:0;text-align:center;padding:1rem}h1{font-size:1.4rem}.err{color:#ff6b6b}</style>
</head><body><main><h1 id="t">Finishing sign-in\u2026</h1><p id="m"></p></main>
<script>
(async () => {
  const p = new URLSearchParams(location.hash.slice(1));
  history.replaceState(null, "", location.pathname);
  const t = document.getElementById("t"), m = document.getElementById("m");
  const fail = (msg) => { t.textContent = "Sign-in didn't finish"; m.textContent = msg; m.className = "err"; };
  if (p.get("error")) return fail(p.get("error"));
  try {
    const r = await fetch("/pair", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: p.get("code") || "", token: p.get("token") || "" }) });
    const j = await r.json();
    if (!r.ok || !j.ok) return fail(j.error || "The Deck refused this sign-in.");
    t.textContent = "Signed in! \u2705";
    m.textContent = "You can close this page and go back to your Steam Deck.";
  } catch (e) { fail("Couldn't reach your Steam Deck. Is the phone on the same Wi-Fi?"); }
})();
</script></body></html>"""


def _lan_ip() -> str:
    """Address other devices on the network can reach. No packets are sent."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _same(a: str, b: str) -> bool:
    """Constant-time string comparison (hmac may not be bundled)."""
    if len(a) != len(b):
        return False
    diff = 0
    for x, y in zip(a.encode(), b.encode()):
        diff |= x ^ y
    return diff == 0


class Plugin:
    settings: dict[str, Any]
    settings_path: str
    _pair_server: Any = None
    _pair_code: str = ""
    _pair_expires: float = 0.0
    _pair_timer: Any = None

    # ---------- lifecycle ----------
    def _ensure(self):
        """Load settings on first use, in case the UI calls in before _main has run."""
        if getattr(self, "settings_path", None):
            return
        self.settings_path = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
        self.settings = json.loads(json.dumps(DEFAULT_SETTINGS))  # deep copy: no shared dicts
        path = self.settings_path
        if not os.path.exists(path):
            # Installed under the old name? Bring over the library, resume points and sign-in.
            parent = os.path.dirname(decky.DECKY_PLUGIN_SETTINGS_DIR)
            for folder in OLD_PLUGIN_FOLDERS:
                old = os.path.join(parent, folder, "settings.json")
                if os.path.exists(old):
                    path = old
                    decky.logger.info(f"Importing settings from {folder}")
                    break
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.settings.update(json.load(f))
        except FileNotFoundError:
            pass  # first run: no settings saved yet, keep defaults
        except Exception as e:  # corrupt file: keep defaults
            decky.logger.error(f"Failed to read settings: {e}")
        if self.settings.get("signinPageUrl") in OLD_SIGNIN_PAGE_URLS:
            self.settings["signinPageUrl"] = DEFAULT_SETTINGS["signinPageUrl"]

    async def _main(self):
        self._ensure()
        decky.logger.info("SideTracks backend loaded")

    async def _unload(self):
        await self._stop_pairing()
        if getattr(self, "settings_path", None):
            self._save()
        decky.logger.info("SideTracks backend unloaded")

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
        # never hand the progress maps to the UI; they can grow large
        return {k: v for k, v in self.settings.items() if k not in PRIVATE_KEYS}

    async def set_setting(self, key: str, value: Any) -> bool:
        self._ensure()
        if key not in DEFAULT_SETTINGS or key in (*PRIVATE_KEYS, "subscriptions"):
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

    async def save_progress(self, guid: str, seconds: float, meta: dict[str, Any] | None = None) -> bool:
        """Remember where an episode stopped. `meta` (title, show, artwork, url,
        duration, feedUrl) puts it on the "Continue listening" list."""
        self._ensure()
        progress = self.settings.setdefault("progress", {})
        history = self.settings.setdefault("history", {})
        duration = float((meta or history.get(guid) or {}).get("duration") or 0)
        finished = duration > 0 and seconds >= duration - min(FINISHED_WITHIN_SECONDS, duration * 0.05)
        if seconds <= 5 or finished:
            progress.pop(guid, None)
            history.pop(guid, None)
        else:
            progress[guid] = int(seconds)
            entry = history.pop(guid, {})  # re-insert so the newest is last
            if meta:
                entry.update({k: meta[k] for k in HISTORY_FIELDS if k in meta})
            if entry.get("url"):
                entry.update(position=int(seconds), updated=int(time.time()))
                history[guid] = entry
        if len(progress) > MAX_PROGRESS_ENTRIES:  # keep the file small
            for k in list(progress)[: len(progress) - MAX_PROGRESS_ENTRIES]:
                del progress[k]
        if len(history) > MAX_HISTORY_ENTRIES:
            for k in list(history)[: len(history) - MAX_HISTORY_ENTRIES]:
                del history[k]
        self._save()
        return True

    async def get_continue_listening(self) -> list[dict[str, Any]]:
        """Episodes started but not finished, most recent first."""
        self._ensure()
        history = self.settings.get("history", {})
        return [{"guid": g, **e} for g, e in reversed(list(history.items()))]

    # ---------- phone sign-in ----------
    async def start_phone_signin(self) -> dict[str, Any]:
        """Open the pairing endpoint. Returns where the phone should send the token."""
        self._ensure()
        await self._stop_pairing()
        self._pair_code = os.urandom(16).hex()
        self._pair_expires = time.monotonic() + PAIRING_TTL_SECONDS
        ip = _lan_ip()  # listen only on the address the phone will use
        self._pair_server = await asyncio.start_server(self._handle_http, host=ip, port=0)
        port = self._pair_server.sockets[0].getsockname()[1]
        self._pair_timer = asyncio.get_running_loop().call_later(
            PAIRING_TTL_SECONDS, lambda: asyncio.ensure_future(self._stop_pairing())
        )
        deck_url = f"http://{ip}:{port}"
        decky.logger.info(f"Phone sign-in waiting on {deck_url}")
        return {"deckUrl": deck_url, "code": self._pair_code, "expiresIn": PAIRING_TTL_SECONDS}

    async def cancel_phone_signin(self) -> bool:
        await self._stop_pairing()
        return True

    async def _stop_pairing(self):
        if self._pair_timer is not None:
            self._pair_timer.cancel()
            self._pair_timer = None
        server, self._pair_server = self._pair_server, None
        self._pair_code = ""
        if server is not None:
            server.close()
            await server.wait_closed()

    async def _handle_http(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        status, ctype, body = 404, "text/plain", b"Not found"
        finish = False
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
            if len(head) > MAX_REQUEST_BYTES:
                raise ValueError("headers too large")
            lines = head.decode("latin-1").split("\r\n")
            method, path, _ = lines[0].split(" ", 2)
            headers = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:] if ln)}
            path = path.split("?", 1)[0]
            if method == "GET" and path == "/callback":
                status, ctype, body = 200, "text/html; charset=utf-8", CALLBACK_PAGE
            elif method == "POST" and path == "/pair":
                length = int(headers.get("content-length", "0"))
                if length > MAX_REQUEST_BYTES:
                    raise ValueError("body too large")
                data = json.loads(await asyncio.wait_for(reader.readexactly(length), timeout=10) or b"{}")
                status, body, finish = await self._pair(data)
                ctype = "application/json"
        except Exception as e:
            status, ctype, body = 400, "application/json", json.dumps({"ok": False, "error": str(e)}).encode()
        try:
            writer.write(
                f"HTTP/1.1 {status} {'OK' if status == 200 else 'Error'}\r\n"
                f"Content-Type: {ctype}\r\nContent-Length: {len(body)}\r\n"
                "Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
        finally:
            writer.close()
        if finish:
            await self._stop_pairing()
            await decky.emit("phone_signin", {"ok": True})

    async def _pair(self, data: dict[str, Any]) -> tuple[int, bytes, bool]:
        def reply(status: int, ok: bool, error: str = "") -> tuple[int, bytes, bool]:
            return status, json.dumps({"ok": ok, "error": error}).encode(), ok

        if not self._pair_code or time.monotonic() > self._pair_expires:
            return reply(410, False, "This sign-in code expired. Start again on the Deck.")
        if not _same(str(data.get("code", "")), self._pair_code):
            return reply(403, False, "Wrong sign-in code. Scan the QR code on the Deck again.")
        token = str(data.get("token", "")).strip()
        if not token or len(token) > 8192:
            return reply(400, False, "Apple didn't return a sign-in token.")
        self.settings["musicUserToken"] = token
        self._save()
        decky.logger.info("Phone sign-in completed")
        return reply(200, True)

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
