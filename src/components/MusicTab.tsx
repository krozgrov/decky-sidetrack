import { ButtonItem, PanelSection, PanelSectionRow, Spinner, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useState } from "react";
import { searchSongs, Song } from "../lib/backend";
import * as mk from "../lib/musickit";
import { player } from "../lib/player";
import { ListRow } from "./ListRow";

type Row = { key: string; title: string; subtitle: string; artwork: string; play: () => void };

export function MusicTab({ onOpenSettings }: { onOpenSettings: () => void }) {
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [loading, setLoading] = useState(false);
  const full = mk.isConfigured() && mk.isAuthorized();

  const search = async () => {
    if (!query.trim()) return;
    setLoading(true);
    try {
      if (full) {
        const items = await mk.search(query, 8);
        setRows(
          items.map((i) => ({
            key: `${i.kind}:${i.id}`,
            title: i.title,
            subtitle: `${i.kind.slice(0, -1)} · ${i.subtitle}`,
            artwork: i.artwork,
            play: () => player.playAppleMusic(i),
          })),
        );
      } else {
        const songs = await searchSongs(query, 25);
        setRows(
          songs
            .filter((s: Song) => s.previewUrl)
            .map((s: Song) => ({
              key: s.id,
              title: s.title,
              subtitle: `${s.artist} · ${s.album}`,
              artwork: s.artwork,
              play: () =>
                player.play({
                  id: s.id,
                  source: "preview",
                  title: s.title,
                  subtitle: s.artist,
                  artwork: s.artwork,
                  url: s.previewUrl,
                  duration: 30,
                }),
            })),
        );
      }
    } catch (e) {
      toaster.toast({ title: "Apple Music", body: String(e) });
      setRows([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <PanelSection title={full ? "Apple Music" : "Apple Music · Previews"}>
        {!full ? (
          <PanelSectionRow>
            <div style={{ fontSize: 12, opacity: 0.75 }}>
              Playing 30-second previews. Connect your Apple Music account in Settings for full tracks
              (experimental).
            </div>
          </PanelSectionRow>
        ) : null}
        <PanelSectionRow>
          <TextField
            label="Songs, albums, artists"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") search();
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!query.trim()} onClick={search}>
            Search
          </ButtonItem>
        </PanelSectionRow>
        {!full ? (
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={onOpenSettings}>
              Connect Apple Music…
            </ButtonItem>
          </PanelSectionRow>
        ) : null}
      </PanelSection>
      {loading || rows ? (
        <PanelSection title="Results">
          {loading ? <PanelSectionRow><Spinner style={{ height: 32 }} /></PanelSectionRow> : null}
          {!loading && rows?.length === 0 ? <PanelSectionRow><div>Nothing found.</div></PanelSectionRow> : null}
          {!loading &&
            rows?.map((r) => (
              <PanelSectionRow key={r.key}>
                <ListRow artwork={r.artwork} title={r.title} subtitle={r.subtitle} onClick={r.play} />
              </PanelSectionRow>
            ))}
        </PanelSection>
      ) : null}
    </>
  );
}
