# Sidetrack: developer guide

Technical details that used to live in the README. Users don't need any of this.

## Installing from source

```bash
pnpm install
pnpm build
# copy to the device (Decky's plugin folder is ~/homebrew/plugins)
rsync -av --exclude node_modules ./ deck@steamdeck:~/homebrew/plugins/decky-apple-music/
ssh deck@steamdeck 'sudo systemctl restart plugin_loader'
```


## Apple Music sign-in and full-length playback

Apple only allows full-length Apple Music playback outside its own apps through **MusicKit JS**, which
needs two things:

1. **A developer token.** This needs an [Apple Developer](https://developer.apple.com) membership.
   Create a key with the MusicKit service, download the `.p8` file, then on a PC run:
   ```bash
   pip install "pyjwt[crypto]"
   python3 tools/generate_developer_token.py --team-id TEAMID --key-id KEYID --key AuthKey_KEYID.p8
   ```
   Paste the token into the plugin's **Settings** tab. It lasts up to 180 days.
2. **Your Apple Music sign-in, from your phone.** Apple's sign-in popup can't open inside Game Mode
   (see `docs/DECKY_PLATFORM_NOTES.md`), so in **Settings** choose **Sign in with your phone**. The
   Deck shows a QR code; scan it with a phone on the same Wi-Fi, tap **Sign in with Apple Music**
   and sign in. The phone hands the sign-in back to the Deck and the QR code closes.

   How it stays safe: the Deck listens only on your local network, only for 5 minutes, and only
   for one sign-in with a random one-time code from the QR code. Tokens travel in the URL fragment,
   which browsers never send to a web server, and the phone page only talks to a private
   (home-network) address.

   The phone page is `site/signin/index.html`, published by GitHub Pages at
   `https://krozgrov.github.io/decky-apple-music/signin/`. GitHub Pages needs this repository to be
   public (or a paid GitHub plan). You can host the page on any HTTPS site instead and set
   `signinPageUrl` in the plugin's `settings.json`. A Music User Token can also be pasted by hand
   under **Music user token (advanced)**.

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
| `src/lib/library.ts` | Your Apple Music library (Apple Music API) |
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


## Apple Music library

`src/lib/library.ts` calls the Apple Music API (`api.music.apple.com/v1/me/...`) through Decky's
`fetchNoCors` with the developer token and the Music User Token: library playlists, albums, artists
and recently played tracks. Songs play in full through MusicKit when it works on the device,
otherwise as 30-second previews (`include=catalog` supplies the preview links).
