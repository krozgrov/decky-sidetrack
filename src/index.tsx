import { definePlugin } from "@decky/api";
import { Focusable, DialogButton, PanelSection, PanelSectionRow, staticClasses } from "@decky/ui";
import { ReactElement, useState } from "react";
import { FaMusic, FaPodcast, FaCog } from "react-icons/fa";
import { SiApplemusic } from "react-icons/si";
import { MusicTab } from "./components/MusicTab";
import { NowPlaying } from "./components/NowPlaying";
import { PodcastsTab } from "./components/PodcastsTab";
import { initMusicKitFromSettings, SettingsTab } from "./components/SettingsTab";
import { getSettings, setCountry } from "./lib/backend";
import { player } from "./lib/player";

type Tab = "podcasts" | "music" | "settings";
let lastTab: Tab = "podcasts";

function TabBar({ tab, setTab }: { tab: Tab; setTab: (t: Tab) => void }) {
  const items: [Tab, ReactElement, string][] = [
    ["podcasts", <FaPodcast />, "Podcasts"],
    ["music", <FaMusic />, "Music"],
    ["settings", <FaCog />, "Settings"],
  ];
  return (
    <PanelSection>
      <PanelSectionRow>
        <Focusable style={{ display: "flex", gap: 6 }} flow-children="horizontal">
          {items.map(([id, icon, label]) => (
            <DialogButton
              key={id}
              onClick={() => setTab(id)}
              style={{
                minWidth: 0,
                flex: 1,
                padding: "8px 0",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 2,
                fontSize: 11,
                opacity: tab === id ? 1 : 0.55,
                borderBottom: tab === id ? "2px solid #fa2d48" : "2px solid transparent",
              }}
            >
              {icon}
              {label}
            </DialogButton>
          ))}
        </Focusable>
      </PanelSectionRow>
    </PanelSection>
  );
}

function Content() {
  const [tab, setTabState] = useState<Tab>(lastTab);
  const setTab = (t: Tab) => {
    lastTab = t;
    setTabState(t);
  };

  return (
    <>
      <NowPlaying />
      <TabBar tab={tab} setTab={setTab} />
      {tab === "podcasts" ? <PodcastsTab /> : null}
      {tab === "music" ? <MusicTab onOpenSettings={() => setTab("settings")} /> : null}
      {tab === "settings" ? <SettingsTab /> : null}
    </>
  );
}

export default definePlugin(() => {
  // Restore volume / speed and, if configured, warm up MusicKit in the background.
  getSettings()
    .then((s) => {
      setCountry(s.country);
      player.setVolume(s.volume ?? 0.8, false);
      player.setRate(s.playbackRate ?? 1, false);
      return initMusicKitFromSettings(s);
    })
    .catch((e) => console.warn("[apple-music] settings load failed", e));

  return {
    name: "Apple Music & Podcasts",
    titleView: <div className={staticClasses.Title}>Apple Music & Podcasts</div>,
    content: <Content />,
    icon: <SiApplemusic />,
    onDismount() {
      // Plugin is being unloaded (not just the QAM closing): stop audio.
      player.stop();
    },
  };
});
