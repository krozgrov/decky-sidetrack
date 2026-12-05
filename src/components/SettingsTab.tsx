import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { checkAppleReachable, Diagnostics, getDiagnostics, getSettings, setCountry, setSetting, Settings, withTimeout } from "../lib/backend";
import * as mk from "../lib/musickit";

const DEFAULTS: Settings = {
  country: "us",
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
  const [authorized, setAuthorized] = useState(mk.isAuthorized());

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

  const connect = async () => {
    setBusy(true);
    try {
      await setSetting("musicDeveloperToken", devToken.trim());
      await mk.configure(devToken.trim(), userToken.trim() || undefined);
      let token = userToken.trim();
      if (!mk.isAuthorized()) token = await mk.authorize();
      if (token) await setSetting("musicUserToken", token);
      setUserToken(token);
      setAuthorized(mk.isAuthorized());
      toaster.toast({ title: "Apple Music", body: mk.isAuthorized() ? "Connected" : "Not authorized" });
    } catch (e) {
      toaster.toast({ title: "Apple Music", body: `Could not connect: ${e}` });
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    await mk.unauthorize().catch(() => undefined);
    await setSetting("musicUserToken", "");
    setUserToken("");
    setAuthorized(false);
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
          <TextField
            label="Music user token (optional)"
            description="Paste one if the sign-in window can't open in Game Mode."
            bIsPassword
            value={userToken}
            onChange={(e) => setUserToken(e.target.value)}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy || !devToken.trim()}
            onClick={connect}
            description={devToken.trim() ? undefined : "Paste a developer token above to enable."}
          >
            {busy ? "Connecting…" : authorized ? "Reconnect" : "Connect Apple Music"}
          </ButtonItem>
        </PanelSectionRow>
        {authorized ? (
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={disconnect}>
              Sign out
            </ButtonItem>
          </PanelSectionRow>
        ) : null}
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
