import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { getSettings, setSetting, Settings } from "../lib/backend";
import * as mk from "../lib/musickit";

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
  const [devToken, setDevToken] = useState("");
  const [userToken, setUserToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [authorized, setAuthorized] = useState(mk.isAuthorized());

  useEffect(() => {
    getSettings().then((v) => {
      setS(v);
      setDevToken(v.musicDeveloperToken);
      setUserToken(v.musicUserToken);
    });
  }, []);

  if (!s) return null;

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
      <PanelSection title="General">
        <PanelSectionRow>
          <DropdownItem
            label="Store country"
            rgOptions={COUNTRIES.map((c) => ({ data: c, label: c.toUpperCase() }))}
            selectedOption={s.country}
            onChange={(o) => {
              setSetting("country", o.data);
              setS({ ...s, country: o.data });
            }}
          />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="Apple Music account (experimental)">
        <PanelSectionRow>
          <div style={{ fontSize: 12, opacity: 0.75 }}>
            Full-length playback needs an Apple Music subscription and a MusicKit developer token. See the
            README for how to generate one. Podcasts and previews work without this.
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
          <ButtonItem layout="below" disabled={busy || !devToken.trim()} onClick={connect}>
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
    </>
  );
}
