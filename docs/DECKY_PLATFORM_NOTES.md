# Decky Loader and Steam platform notes

The rules this plugin follows, each checked against a primary source. Read this before
changing how the plugin talks to the network, the backend or the Steam UI.

Sources:
- Decky Loader source: <https://github.com/SteamDeckHomebrew/decky-loader>
  (`backend/pyinstaller.spec`, `backend/decky_loader/plugin/sandboxed_plugin.py`,
  `backend/decky_loader/plugin/plugin.py`, `backend/decky_loader/utilities.py`,
  `frontend/src/plugin-loader.tsx`)
- Official plugin template: <https://github.com/SteamDeckHomebrew/decky-plugin-template>
- Decky wiki (plugin development, store submission): <https://wiki.deckbrew.xyz>
- Types: `node_modules/@decky/api/dist/index.d.ts`, `node_modules/@decky/ui`

## 1. The Python backend runs in Decky's frozen Python

Decky Loader is a PyInstaller binary. `main.py` is executed by **that** interpreter, which
contains only the standard-library modules Decky itself imports, plus the `hiddenimports`
in `pyinstaller.spec` (`logging.handlers`, `sqlite3`, `http.server`, `socketserver`,
`configparser`). Your system Python and `pip` are irrelevant on the device.

- Importing a module that isn't bundled fails at load. `sandboxed_plugin.py` then logs
  `Failed to start <plugin>!` and exits the backend process.
- A dead backend **does not return an error to the UI**: `plugin.execute_method` waits for
  the socket forever, so every `callable()` hangs. Always wrap calls in a timeout.
- Third-party Python packages must be vendored in `py_modules/` (added to `sys.path`).

**This plugin's rule:** `main.py` only stores data, using `json`, `os`, `typing` (and
`sys`/`platform` for diagnostics). `tests/test_backend.py` enforces the allowlist.

## 2. The `decky` module

Only names defined in `decky_loader/plugin/imports/decky.py` exist, for example
`DECKY_PLUGIN_SETTINGS_DIR`, `DECKY_PLUGIN_RUNTIME_DIR`, `DECKY_PLUGIN_LOG_DIR`,
`DECKY_PLUGIN_DIR`, `DECKY_USER_HOME`, `logger`, `emit`. There is no `DECKY_SETTINGS_DIR`.

## 3. Calling the backend (`api_version: 1`)

- `Plugin()` is instantiated, then `_main()` runs as a task. Calls can arrive before
  `_main` finishes, so load state lazily.
- `callable("name")(a, b)` calls `await plugin.name(a, b)` with positional args decoded
  from JSON. The return value goes through `json.dumps`, so return JSON types only.
- An exception becomes a rejected promise in the UI with `str(e)` as the message.
- Methods starting with `_` can't be called from the UI.

## 4. Network access from the UI: `fetchNoCors`

`fetchNoCors(url, init)` from `@decky/api` sends the request through Decky's own backend
(`/fetch` route, aiohttp with certifi). It avoids CORS and certificate problems and needs
no Python in the plugin. Headers are passed as a plain object. This plugin uses it for
every Apple request (`src/lib/apple.ts`).

## 5. Audio and other media

- Play audio in the UI with an `HTMLAudioElement` created at module scope. It keeps playing
  while the Quick Access Menu is closed and a game runs.
- Decky's `getExternalResourceURL(url)` returns a proxied URL that Decky's source describes
  as "useful for audio/video streams". The proxy forwards request headers (including
  `Range`, so seeking works). The player tries the direct URL first and falls back to this
  proxy if the element reports an error (`src/lib/player.ts`).

## 6. Frontend bundle

- Build with `@decky/rollup`. It maps `react`, `react/jsx-runtime`, `react-dom` and
  `@decky/ui` to Steam's globals (`SP_REACT`, `SP_JSX`, `SP_REACTDOM`, `DFL`) and must
  produce a **single** `dist/index.js`. Don't use dynamic `import()`, which would split it.
- `tsconfig.json` uses `"jsx": "react-jsx"`, matching the template.
- Use `@decky/ui` components for anything focusable so controller navigation works.

## 7. Steam UI limits relevant to Apple Music

- **Popups:** the Steam UI isn't a normal browser tab. Decky opens external pages with
  `Navigation.NavigateToExternalWeb(url)`, not `window.open`. MusicKit's `authorize()`
  relies on a popup that reports back to its opener, so signing in to Apple Music from
  Game Mode is not expected to work. The plan is a phone sign-in (QR code) that hands
  the Music User Token to the Deck.
- **DRM:** full Apple Music tracks need Widevine in the Steam client's Chromium build.
  Unverified, so full playback is experimental. 30-second previews and podcasts are
  plain audio files and need neither an account nor DRM.

## 8. Packaging and distribution

Zip layout (from the template README):

```
decky-apple-music/
  dist/index.js      required
  package.json       required
  plugin.json        required
  main.py            required when there's a Python backend
  LICENSE            required
  README.md          optional
```

For the Decky plugin store: the template asks for pnpm v9 in CI and for the template's
license to be kept at the bottom of `LICENSE` when a plugin is derived from it.

## 9. How we test without a device

- `python -m unittest discover tests`: backend logic, the import allowlist, and every
  public method called the way Decky calls it (JSON in, `json.dumps` out).
- `pnpm build && pnpm build:harness && pnpm test:ui`: runs the real `dist/index.js` in
  Chromium with stand-ins for Steam's React, `@decky/ui` and Decky's loader API.
  `main.py` runs behind it through `tests/ui/py_bridge.py`, which copies Decky's loading
  and messaging code. Apple's services are answered from `tests/ui/fixtures`.
  Scenarios: every tab renders, settings and diagnostics, a preview plays, the proxy
  fallback, the podcast flow with library and resume, and a dead backend.

What only a device can confirm: Steam's real CSP and media policy, controller focus and
navigation, MusicKit loading and DRM, and Apple's live responses.
