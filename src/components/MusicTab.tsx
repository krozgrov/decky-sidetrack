import { ButtonItem, PanelSection, PanelSectionRow, Spinner, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { searchSongs, Song, topSongs } from "../lib/backend";
import * as mk from "../lib/musickit";
import { player } from "../lib/player";
import { ListRow } from "./ListRow";

type Row = { key: string; title: string; subtitle: string; artwork: string; play: () => void };

const previewRow = (s: Song): Row => ({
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
});

// Kept between menu opens so the chart isn't refetched every time.
let cachedTop: Row[] | null = null;

export function MusicTab({ onOpenSettings }: { onOpenSettings: () => void }) {
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [heading, setHeading] = useState("Top Songs · tap to play a preview");
  const [loading, setLoading] = useState(false);
  const full = mk.isConfigured() && mk.isAuthorized();

  useEffect(() => {
    if (full) return;
    if (cachedTop) {
      setRows(cachedTop);
      return;
    }
    setLoading(true);
    topSongs(20)
      .then((songs) => {
        cachedTop = songs.filter((s) => s.previewUrl).map(previewRow);
        setRows(cachedTop);
      })
      .catch((e) => {
        console.error("[apple-music] top songs failed", e);
        setRows([]);
        toaster.toast({ title: "Apple Music", body: `Couldn't load Top Songs: ${e}` });
      })
      .finally(() => setLoading(false));
  }, [full]);

  const search = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setHeading(`Results for “${query}”`);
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
        setRows(songs.filter((s) => s.previewUrl).map(previewRow));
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
      <PanelSection title={full ? "Apple Music" : "Apple Music · 30-second previews"}>
        {!full ? (
          <PanelSectionRow>
            <div style={{ fontSize: 12, opacity: 0.75 }}>
              Previews need no account. Tap any song below, or search.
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
      </PanelSection>
      {loading || rows ? (
        <PanelSection title={heading}>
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
      {!full ? (
        <PanelSection title="Full-length songs">
          <PanelSectionRow>
            <div style={{ fontSize: 12, opacity: 0.75 }}>
              Optional and experimental. Needs an Apple Music subscription and an Apple Developer token.
            </div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={onOpenSettings}>
              Set up full-length playback…
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      ) : null}
    </>
  );
}
