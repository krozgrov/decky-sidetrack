import { ButtonItem, ConfirmModal, PanelSection, PanelSectionRow, showModal, ToggleField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { widevineDisable, widevineEnable, WidevineResult, widevineStatus, WidevineStatus, withTimeout } from "../lib/backend";
import * as mk from "../lib/musickit";

/* eslint-disable @typescript-eslint/no-explicit-any */
declare const SteamClient: any;

const TITLE = "Full-length songs";
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/**
 * Steam's own restart (the same as Power → Restart Steam). Decky's "reload" only reloads the
 * UI; Steam's browser loads Widevine when its browser process starts, so it has to be this.
 */
function restartSteam() {
  try {
    SteamClient.User.StartRestart(false);
  } catch {
    toaster.toast({ title: TITLE, body: "Restart Steam from the power menu to finish." });
  }
}

function askToRestart() {
  showModal(
    <ConfirmModal
      strTitle="Restart Steam now?"
      strDescription="Full-length songs start after Steam restarts."
      strOKButtonText="Restart"
      strCancelButtonText="Later"
      onOK={restartSteam}
    />,
  );
}

/**
 * Settings → Full-length songs. Apple Music sends full tracks only to a browser with Widevine.
 * Steam's browser supports it but has no library, so the backend copies the one Google Chrome
 * or Brave already has into Steam's browser profile (see main.py, widevine_*).
 */
export function FullLengthSongs() {
  const [status, setStatus] = useState<WidevineStatus | null>(null);
  const [loaded, setLoaded] = useState<boolean | null>(null); // Widevine in Steam's browser right now
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    try {
      setStatus(await withTimeout(widevineStatus(), 10000, "Plugin backend"));
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    void refresh();
    void mk.widevineAvailable().then(setLoaded);
  }, []);

  const run = async (action: () => Promise<WidevineResult>, after: () => void) => {
    setBusy(true);
    setError(null);
    try {
      const r = await withTimeout(action(), 60000, "Plugin backend");
      if (r.ok) after();
      else setError(r.error ?? "Something went wrong.");
    } catch (e) {
      setError(errText(e));
    } finally {
      await refresh();
      setBusy(false);
    }
  };

  const on = !!status?.installedVersion;
  let description: string;
  let disabled = busy;
  if (!status) {
    description = "Checking…";
    disabled = true;
  } else if (!status.profileFound) {
    description = "Not available on this device.";
    disabled = true;
  } else if (on) {
    description = loaded ? "On." : "Turns on after Steam restarts.";
  } else if (loaded) {
    description = "Off after Steam restarts.";
  } else if (status.sourceVersion) {
    description = `Uses the Widevine library from ${status.sourceName}.`;
  } else {
    description = "Install Google Chrome from Discover first.";
    disabled = true;
  }

  return (
    <PanelSection title={TITLE}>
      <PanelSectionRow>
        <ToggleField
          label={TITLE}
          description={description}
          checked={on}
          disabled={disabled}
          onChange={(value: boolean) =>
            value
              ? run(widevineEnable, askToRestart)
              : run(widevineDisable, () => toaster.toast({ title: TITLE, body: "Off after Steam restarts." }))
          }
        />
      </PanelSectionRow>
      {on && status?.updateAvailable ? (
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy}
            onClick={() => run(widevineEnable, askToRestart)}
            description={`${status.sourceName} has a newer version (${status.sourceVersion}).`}
          >
            Update Widevine
          </ButtonItem>
        </PanelSectionRow>
      ) : null}
      {error ? (
        <PanelSectionRow>
          <div style={{ color: "#ff6b6b", fontSize: 12, wordBreak: "break-word" }}>{error}</div>
        </PanelSectionRow>
      ) : null}
    </PanelSection>
  );
}
