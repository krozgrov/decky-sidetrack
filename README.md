# Sidetrack

**Music and podcasts while you play.** Sidetrack adds Apple Podcasts and Apple Music to your Steam
Deck's Quick Access Menu (the `…` button), so you can listen without leaving your game.

Sidetrack works on Steam Deck and other SteamOS devices with [Decky Loader](https://decky.xyz)
installed.

## What you can do

**Podcasts**
- Browse the top charts or search for any show
- Add shows to **Your Library**
- **Continue listening** picks up exactly where you stopped
- Play at 0.5× to 3× speed

**Music**
- Play 30-second previews of any song, or of today's Top Songs. No account needed.
- Sign in with your Apple Music account to browse **your playlists, albums, artists and recently
  played** songs (see "Signing in" below)

Audio keeps playing when you close the menu or switch games, and it mixes with your game's sound.
Use the Now Playing controls at the top of Sidetrack to pause, skip, seek and change the volume.

## Install

1. Install [Decky Loader](https://decky.xyz) if you haven't already.
2. Download **`decky-apple-music.zip`** from the [latest release](../../releases/latest).
3. On your Deck, open the Quick Access Menu (`…`) → **Decky** → ⚙️ Settings. Turn on
   **Developer mode**, then go to the **Developer** tab and choose **Install plugin from ZIP file**.
4. Open the Quick Access Menu again and find **Sidetrack** in the Decky tab.

## Signing in to Apple Music (optional)

You don't need to sign in for podcasts or song previews.

To see your own library, open **Settings** in Sidetrack and choose **Sign in with your phone**:

1. A QR code appears on your Deck.
2. Scan it with your phone's camera. Your phone must be on the same Wi-Fi as your Deck.
3. Tap **Sign in with Apple Music** and sign in with your Apple Account.
4. The Deck says **Signed in ✅** and the QR code closes.

The QR code only works for 5 minutes, and only once. Your sign-in goes straight from your phone to
your Deck over your home network.

> **Heads-up:** signing in needs an Apple developer token in Settings. While Sidetrack is in early
> testing, that token comes from the person who set it up for you (see
> [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)). Full-length songs are experimental: if they don't
> play on your device, Sidetrack plays 30-second previews instead.

## Troubleshooting

- **Nothing loads.** Check that your Deck is online. **Settings → Run diagnostics** shows what's
  working.
- **The QR code expired.** Close it and choose **Sign in with your phone** again.
- **Your phone says it can't reach your Deck.** Make sure both are on the same Wi-Fi network (not a
  guest network).

Found a bug? [Open an issue](../../issues) and include the diagnostics output.

## Privacy

Sidetrack talks only to Apple's services and to the podcast feeds you choose. Your library, resume
points and sign-in are stored only on your Deck.

---

Sidetrack is an unofficial, independent project. It is not affiliated with, endorsed by, or
sponsored by Apple Inc. Apple Music and Apple Podcasts are trademarks of Apple Inc., used here only
to describe what Sidetrack works with.

For developers: see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) and
[docs/DECKY_PLATFORM_NOTES.md](docs/DECKY_PLATFORM_NOTES.md).

License: MIT
