import { ButtonItem, PanelSection, PanelSectionRow } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { widevineDisable, widevineEnable, WidevineResult, widevineStatus, WidevineStatus, withTimeout } from "../lib/backend";
import * as mk from "../lib/musickit";

/* eslint-disable @typescript-eslint/no-explicit-any */
declare const SteamClient: any;

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Steam's own restart (the same as Power → Restart Steam). */
function restartSteam() {
  try {
    SteamClient.User.StartRestart(false);
  } catch {
    toaster.toast({ title: "Full-length songs", body: "Restart Steam from the power menu to finish." });
  }
}

/**
 * Settings → Full-length songs. Apple Music sends full tracks only to a browser with Widevine.
 * Steam's browser supports Widevine but has no library, so the backend copies the one Google
 * Chrome or Brave already downloaded into Steam's browser profile. Steam's browser loads it
 * when it starts, so one Steam restart is needed (now, or whenever Steam next starts).
 */
export function FullLengthSongs() {
  const [status, setStatus] = useState<WidevineStatus | null>(null);
  const [loaded, setLoaded] = useState<boolean | null>(null); // Widevine in Steam's browser right now
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    try {
      setStatus(await withTimeout(widevineStatus(), 10000, "Plugin backend"));
      setError(null);
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    void refresh();
    void mk.widevineAvailable().then(setLoaded);
  }, []);

  const run = async (action: () => Promise<WidevineResult>, done: string) => {
    setBusy(true);
    try {
      const r = await withTimeout(action(), 60000, "Plugin backend");
      if (r.ok) toaster.toast({ title: "Full-length songs", body: done });
      else setError(r.error ?? "Something went wrong.");
    } catch (e) {
      setError(errText(e));
    } finally {
      await refresh();
      setBusy(false);
    }
  };

  const enable = () => run(widevineEnable, "Ready. Full songs start after Steam restarts.");
  const disable = () => run(widevineDisable, "Turned off. Steam stops using it after a restart.");

  let message: string;
  const buttons: { label: string; onClick: () => void; description?: string }[] = [];
  if (!status) {
    message = error ? "" : "Checking…";
  } else if (!status.profileFound) {
    message = "Steam's browser data wasn't found on this device, so full-length songs can't be turned on.";
  } else if (status.installedVersion && loaded) {
    message = `✅ On. Steam's browser uses Widevine ${status.installedVersion}.`;
    if (status.updateAvailable) {
      buttons.push({
        label: "Update Widevine",
        onClick: enable,
        description: `${status.sourceName} has ${status.sourceVersion}. Takes effect after Steam restarts.`,
      });
    }
    buttons.push({ label: "Turn off", onClick: disable });
  } else if (status.installedVersion) {
    message =
      "Ready. Full songs start after Steam restarts, now or the next time Steam or your Deck starts. " +
      "That first start takes a little longer than usual.";
    buttons.push({ label: "Restart Steam now", onClick: restartSteam });
    buttons.push({ label: "Turn off", onClick: disable });
  } else if (loaded) {
    message = "Turned off. Steam's browser stops using Widevine after Steam restarts.";
  } else if (status.sourceVersion) {
    message =
      `Songs play as 30-second previews because Steam's browser has no Widevine, which Apple Music needs for ` +
      `full tracks. SideTracks can copy the Widevine library ${status.sourceName} already has into Steam's ` +
      `browser. Steam restarts once.`;
    buttons.push({ label: "Enable full-length songs", onClick: enable });
  } else {
    message =
      "Songs play as 30-second previews because Steam's browser has no Widevine, which Apple Music needs for full " +
      "tracks. Install Google Chrome from Discover in Desktop Mode, then come back here to turn on full-length songs.";
  }

  return (
    <PanelSection title="Full-length songs">
      {message ? (
        <PanelSectionRow>
          <div style={{ fontSize: 12, lineHeight: 1.5 }} data-testid="widevine-status">
            {message}
          </div>
        </PanelSectionRow>
      ) : null}
      {error ? (
        <PanelSectionRow>
          <div style={{ color: "#ff6b6b", fontSize: 12, wordBreak: "break-word" }}>{error}</div>
        </PanelSectionRow>
      ) : null}
      {buttons.map((b) => (
        <PanelSectionRow key={b.label}>
          <ButtonItem layout="below" disabled={busy} onClick={b.onClick} description={b.description}>
            {b.label}
          </ButtonItem>
        </PanelSectionRow>
      ))}
      <PanelSectionRow>
        <div style={{ fontSize: 11, opacity: 0.6 }}>Needs an Apple Music subscription and sign-in.</div>
      </PanelSectionRow>
    </PanelSection>
  );
}
