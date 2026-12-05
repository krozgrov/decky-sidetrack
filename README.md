# Apple Music & Podcasts for Decky

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for Steam Deck and other
SteamOS devices (Steam Machine, Legion Go S, Bazzite handhelds) that lets you listen to **Apple
Podcasts** and **Apple Music** from the Quick Access Menu (`…` button) while a game is running.

Audio plays inside the Steam client, so it keeps going when you close the menu or switch games, and it
mixes with game audio. Game Mode's normal volume controls apply.

> Unofficial. Not affiliated with or endorsed by Apple. Apple Music and Apple Podcasts are trademarks of
> Apple Inc.

## Features

| | Works with no account | Needs Apple Music subscription |
|---|---|---|
| **Podcasts**: search, top charts, episode lists | ✅ | |
| **Podcasts**: library, resume where you left off, 0.5×–3× speed | ✅ | |
| **Music**: search songs, play 30-second previews | ✅ | |
| **Music**: full songs, albums, playlists, stations | | ✅ *experimental* (see below) |

Plus a Now Playing card with seek, ±15/30 s, volume, and stop.

## Install

### From a release zip
1. Install [Decky Loader](https://decky.xyz).
2. Download `decky-apple-music.zip` from this repo's **Releases** page (or the latest **Build** workflow
   run's artifact).
3. On the device: Quick Access Menu → Decky → ⚙️ → enable **Developer mode** → **Developer** tab →
   **Install plugin from ZIP file**.

### From source
```bash
pnpm install
pnpm build
# copy to the device (Decky's plugin folder is ~/homebrew/plugins)
rsync -av --exclude node_modules ./ deck@steamdeck:~/homebrew/plugins/decky-apple-music/
ssh deck@steamdeck 'sudo systemctl restart plugin_loader'
```

## Connecting Apple Music (experimental)

Apple only allows full-length Apple Music playback outside its own apps through **MusicKit JS**, which
needs two things:

1. **A developer token.** This needs an [Apple Developer](https://developer.apple.com) membership.
   Create a key with the MusicKit service, download the `.p8` file, then on a PC run:
   ```bash
   pip install "pyjwt[crypto]"
   python3 tools/generate_developer_token.py --team-id TEAMID --key-id KEYID --key AuthKey_KEYID.p8
   ```
   Paste the token into the plugin's **Settings** tab. It lasts up to 180 days.
2. **Your Apple Music sign-in.** Apple's sign-in popup is not expected to open inside Game Mode
   (see `docs/DECKY_PLATFORM_NOTES.md`). For now, paste a Music User Token into the optional field.
   A phone sign-in with a QR code is planned.

**Known limitation:** Apple Music tracks are DRM-protected (Widevine on Linux). Whether the Steam
client's built-in Chromium can decrypt them depends on the Steam client build. If full tracks fail with a
playback error, previews and podcasts still work. Reports from different devices and Steam versions
are welcome in Issues.

Podcasts never need any of this. Podcast episodes are ordinary audio files from each show's public RSS
feed.

## How it works

```
Quick Access Menu (React, @decky/ui)
 ├─ Podcasts tab ──► Decky fetchNoCors ──► iTunes Search / Lookup, Apple top charts, RSS feeds
 │                   (feed XML parsed in the UI)
 ├─ Music tab ─────► Decky fetchNoCors ──► iTunes Search (previews)
 │                └► MusicKit JS v3 (full catalog, needs tokens)
 ├─ Player (module-level HTMLAudioElement, Decky media proxy fallback; or MusicKit)
 └─ Python backend (main.py) ──► settings.json (library, resume positions, tokens)
```

| Path | What it does |
|---|---|
| `main.py` | Backend: stores settings, podcast library and resume positions |
| `src/lib/apple.ts` | Apple search, charts and feeds via Decky's `fetchNoCors` |
| `src/lib/feed.ts` | Parses podcast RSS feeds with the browser's XML parser |
| `src/lib/player.ts` | Playback engine shared by podcasts, previews and MusicKit |
| `src/lib/musickit.ts` | Loads and wraps MusicKit JS |
| `src/components/*` | Quick Access Menu UI |
| `tools/generate_developer_token.py` | Makes a MusicKit developer token from your `.p8` key |
| `tests/` | Backend unit tests and the end-to-end UI harness (`tests/ui`) |
| `docs/DECKY_PLATFORM_NOTES.md` | Decky and Steam platform rules this plugin follows, with sources |

Settings are stored in `~/homebrew/settings/decky-apple-music/settings.json`. Your developer and user
tokens are stored there in plain text, so treat that file like a password.

## Development

```bash
pnpm install
pnpm watch          # rebuild on change
pnpm typecheck
python3 -m unittest discover tests
pnpm build && pnpm build:harness && pnpm test:ui   # end-to-end harness in Chromium
```

## Roadmap

- Download podcast episodes for offline play
- Queue / up next and auto-play next episode
- Steam media controls (lock-screen style) integration
- Apple Music library and recently played (needs a working MusicKit session)

## License

MIT
