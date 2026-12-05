import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, showModal, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import {
  checkAppleReachable,
  Diagnostics,
  getDiagnostics,
  getSettings,
  phoneSigninUrl,
  setCountry,
  setSetting,
  Settings,
  startPhoneSignin,
  withTimeout,
} from "../lib/backend";
import { PhoneSigninModal } from "./PhoneSignin";
import * as mk from "../lib/musickit";

const DEFAULTS: Settings = {
  country: "us",
  signinPageUrl: "https://krozgrov.github.io/decky-apple-music/signin/",
  subscriptions: [],
  volume: 0.8,
  playbackRate: 1,
  musicDeveloperToken: "",
  musicUserToken: "",
};

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

const COUNTRIES = ["us", "ca", "gb", "au", "nz", "ie", "de", "fr", "es", "it", "nl", "se", "jp", "br", "mx", "in"];

export async function initMusicKitFromSettings(s: Settings): Promise<void> {
  if (!s.musicDeveloperToken) return;
  try {
    await mk.configure(s.musicDeveloperToken, s.musicUserToken || undefined);
  } catch (e) {
    console.warn("[apple-music] MusicKit init failed", e);
  }
}

export function SettingsTab() {
  const [s, setS] = useState<Settings | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [diag, setDiag] = useState<Diagnostics | null>(null);
  const [apple, setApple] = useState<string | null>(null);
  const [diagError, setDiagError] = useState<string | null>(null);
  const [diagBusy, setDiagBusy] = useState(false);
  const [devToken, setDevToken] = useState("");
  const [userToken, setUserToken] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    withTimeout(getSettings(), 10000, "Plugin backend")
      .then((v) => {
        setS(v);
        setDevToken(v.musicDeveloperToken);
        setUserToken(v.musicUserToken);
      })
      .catch((e) => {
        console.error("[apple-music] get_settings failed", e);
        setLoadError(errText(e));
        setS(DEFAULTS);
      });
  }, []);

  const runDiagnostics = async () => {
    setDiagBusy(true);
    setDiagError(null);
    setApple("checking…");
    const appleCheck = checkAppleReachable()
      .then(() => setApple("reachable"))
      .catch((e) => setApple(`unreachable (${errText(e)})`));
    try {
      setDiag(await withTimeout(getDiagnostics(), 10000, "Plugin backend"));
    } catch (e) {
      setDiag(null);
      setDiagError(errText(e));
    }
    await appleCheck;
    setDiagBusy(false);
  };

  if (!s) {
    return (
      <PanelSection title="Settings">
        <PanelSectionRow>
          <div style={{ fontSize: 12, opacity: 0.75 }}>Loading settings…</div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const signedIn = !!userToken.trim();

  /** Apply saved tokens to MusicKit. Full playback is experimental; failures are reported, not fatal. */
  const applyTokens = async (dev: string, user: string) => {
    try {
      await mk.configure(dev, user || undefined);
    } catch (e) {
      console.warn("[apple-music] MusicKit configure failed", e);
      toaster.toast({ title: "Apple Music", body: `Signed in, but MusicKit didn't load: ${errText(e)}` });
    }
  };

  const signInWithPhone = async () => {
    const dev = devToken.trim();
    setBusy(true);
    try {
      await setSetting("musicDeveloperToken", dev);
      const session = await withTimeout(startPhoneSignin(), 10000, "Plugin backend");
      const url = phoneSigninUrl(s?.signinPageUrl || DEFAULTS.signinPageUrl, session, dev);
      showModal(
        <PhoneSigninModal
          url={url}
          expiresIn={session.expiresIn}
          onSignedIn={async () => {
            const fresh = await getSettings();
            setUserToken(fresh.musicUserToken);
            toaster.toast({ title: "Apple Music", body: "Signed in from your phone" });
            await applyTokens(dev, fresh.musicUserToken);
          }}
        />,
      );
    } catch (e) {
      toaster.toast({ title: "Apple Music", body: `Couldn't start phone sign-in: ${errText(e)}` });
    } finally {
      setBusy(false);
    }
  };

  const savePastedToken = async () => {
    await setSetting("musicDeveloperToken", devToken.trim());
    await setSetting("musicUserToken", userToken.trim());
    toaster.toast({ title: "Apple Music", body: "Tokens saved" });
    await applyTokens(devToken.trim(), userToken.trim());
  };

  const disconnect = async () => {
    await mk.unauthorize().catch(() => undefined);
    await setSetting("musicUserToken", "");
    setUserToken("");
  };

  return (
    <>
      {loadError ? (
        <PanelSection title="Problem loading settings">
          <PanelSectionRow>
            <div style={{ color: "#ff6b6b", fontSize: 12, wordBreak: "break-word" }}>
              {loadError}. Showing defaults; changes may not be saved. Run Diagnostics below and check
              Decky's plugin log.
            </div>
          </PanelSectionRow>
        </PanelSection>
      ) : null}
      <PanelSection title="General">
        <PanelSectionRow>
          <DropdownItem
            label="Store country"
            rgOptions={COUNTRIES.map((c) => ({ data: c, label: c.toUpperCase() }))}
            selectedOption={s.country}
            onChange={(o) => {
              setSetting("country", o.data);
              setCountry(o.data);
              setS({ ...s, country: o.data });
            }}
          />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="Full-length Apple Music (optional, experimental)">
        <PanelSectionRow>
          <div style={{ fontSize: 12, opacity: 0.75 }}>
            Not needed for 30-second previews or podcasts. Full songs need an Apple Music subscription and an
            Apple Developer (MusicKit) token. See the README for how to create one.
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <TextField
            label="Developer token (JWT)"
            bIsPassword
            value={devToken}
            onChange={(e) => setDevToken(e.target.value)}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={{ fontSize: 12 }} data-testid="signin-status">
            {signedIn ? "✅ Signed in to Apple Music" : "Not signed in"}
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy || !devToken.trim()}
            onClick={signInWithPhone}
            description={devToken.trim() ? "Shows a QR code to scan with your phone." : "Paste a developer token above to enable."}
          >
            {busy ? "Starting…" : signedIn ? "Sign in again with your phone" : "Sign in with your phone"}
          </ButtonItem>
        </PanelSectionRow>
        {signedIn ? (
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={disconnect}>
              Sign out
            </ButtonItem>
          </PanelSectionRow>
        ) : null}
        <PanelSectionRow>
          <TextField
            label="Music user token (advanced)"
            description="Only if you already have one. Phone sign-in fills this in for you."
            bIsPassword
            value={userToken}
            onChange={(e) => setUserToken(e.target.value)}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!devToken.trim() || !userToken.trim()} onClick={savePastedToken}>
            Save pasted tokens
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="Diagnostics">
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={diagBusy} onClick={runDiagnostics}>
            {diagBusy ? "Checking…" : "Run diagnostics"}
          </ButtonItem>
        </PanelSectionRow>
        {diagError ? (
          <PanelSectionRow>
            <div style={{ color: "#ff6b6b", fontSize: 12, wordBreak: "break-word" }}>
              Backend not responding: {diagError}
            </div>
          </PanelSectionRow>
        ) : null}
        {apple ? (
          <PanelSectionRow>
            <div style={{ fontSize: 12, color: apple.startsWith("unreachable") ? "#ff6b6b" : undefined }}>
              Apple servers (via Decky): {apple}
            </div>
          </PanelSectionRow>
        ) : null}
        {diag ? (
          <PanelSectionRow>
            <div style={{ fontSize: 12, lineHeight: 1.5, wordBreak: "break-word" }}>
              <div>Backend: {diag.backend}</div>
              <div>Python: {diag.python}</div>
              <div>System: {diag.platform}</div>
              <div style={{ opacity: 0.6 }}>Settings file: {diag.settingsPath}</div>
            </div>
          </PanelSectionRow>
        ) : null}
      </PanelSection>
    </>
  );
}
