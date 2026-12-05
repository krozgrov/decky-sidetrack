import { ButtonItem, PanelSection, PanelSectionRow, Spinner, TextField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { FaCheck, FaPlus } from "react-icons/fa";
import {
  Episode,
  Feed,
  getContinueListening,
  getSubscriptions,
  HistoryItem,
  loadFeed,
  Podcast,
  searchPodcasts,
  subscribe,
  topPodcasts,
  unsubscribe,
} from "../lib/backend";
import { formatTime, player } from "../lib/player";
import { ListRow } from "./ListRow";

function fmtDate(ts: number) {
  return ts ? new Date(ts * 1000).toLocaleDateString() : "";
}

function playEpisode(podcast: Podcast, feed: Feed, ep: Episode) {
  const nearEnd = ep.duration && ep.position > ep.duration - 30;
  player.play({
    id: ep.guid,
    source: "podcast",
    title: ep.title,
    subtitle: podcast.title || feed.title,
    artwork: ep.artwork || podcast.artwork,
    url: ep.url,
    duration: ep.duration,
    startAt: nearEnd ? 0 : ep.position,
    feedUrl: podcast.feedUrl,
  });
}

function resume(h: HistoryItem) {
  player.play({
    id: h.guid,
    source: "podcast",
    title: h.title,
    subtitle: h.show,
    artwork: h.artwork,
    url: h.url,
    duration: h.duration,
    startAt: h.position,
    feedUrl: h.feedUrl,
  });
}

const timeLeft = (h: HistoryItem) =>
  h.duration ? `${formatTime(Math.max(0, h.duration - h.position))} left` : `stopped at ${formatTime(h.position)}`;

function EpisodeList({ podcast, onBack }: { podcast: Podcast; onBack: () => void }) {
  const [feed, setFeed] = useState<Feed | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [subscribed, setSubscribed] = useState(false);

  useEffect(() => {
    loadFeed(podcast.feedUrl, 60).then(setFeed).catch((e) => setError(String(e)));
    getSubscriptions().then((subs) => setSubscribed(subs.some((s) => s.feedUrl === podcast.feedUrl)));
  }, [podcast.feedUrl]);

  const toggleSub = async () => {
    if (subscribed) await unsubscribe(podcast.feedUrl);
    else await subscribe(podcast);
    setSubscribed(!subscribed);
    toaster.toast({ title: podcast.title, body: subscribed ? "Removed from library" : "Added to library" });
  };

  return (
    <PanelSection title={podcast.title}>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={onBack}>
          ← Back
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={toggleSub}>
          {subscribed ? <><FaCheck /> In library</> : <><FaPlus /> Add to library</>}
        </ButtonItem>
      </PanelSectionRow>
      {error ? <PanelSectionRow><div style={{ color: "#ff6b6b" }}>{error}</div></PanelSectionRow> : null}
      {!feed && !error ? <PanelSectionRow><Spinner style={{ height: 32 }} /></PanelSectionRow> : null}
      {feed?.episodes.map((ep) => (
        <PanelSectionRow key={ep.guid}>
          <ListRow
            artwork={ep.artwork || podcast.artwork}
            title={ep.title}
            subtitle={[
              fmtDate(ep.published),
              ep.duration ? formatTime(ep.duration) : "",
              ep.position ? `resume ${formatTime(ep.position)}` : "",
            ]
              .filter(Boolean)
              .join(" · ")}
            onClick={() => playEpisode(podcast, feed, ep)}
          />
        </PanelSectionRow>
      ))}
    </PanelSection>
  );
}

export function PodcastsTab() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Podcast[] | null>(null);
  const [library, setLibrary] = useState<Podcast[]>([]);
  const [heading, setHeading] = useState("Top Podcasts");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState<Podcast | null>(null);
  const [recent, setRecent] = useState<HistoryItem[]>([]);

  useEffect(() => {
    getSubscriptions().then(setLibrary).catch(() => undefined);
    getContinueListening().then(setRecent).catch(() => undefined);
  }, [open]);

  const run = async (fn: () => Promise<Podcast[]>, title: string) => {
    setLoading(true);
    setHeading(title);
    try {
      setResults(await fn());
    } catch (e) {
      toaster.toast({ title: "Apple Podcasts", body: String(e) });
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  if (open) return <EpisodeList podcast={open} onBack={() => setOpen(null)} />;

  return (
    <>
      {recent.length ? (
        <PanelSection title="Continue listening">
          {recent.slice(0, 5).map((h) => (
            <PanelSectionRow key={h.guid}>
              <ListRow artwork={h.artwork} title={h.title} subtitle={`${h.show} · ${timeLeft(h)}`} onClick={() => resume(h)} />
            </PanelSectionRow>
          ))}
        </PanelSection>
      ) : null}

      <PanelSection title="Your Library">
        {library.length === 0 ? (
          <PanelSectionRow>
            <div style={{ fontSize: 12, opacity: 0.7 }}>Open a show and choose “Add to library” to keep it here.</div>
          </PanelSectionRow>
        ) : (
          library.map((p) => (
            <PanelSectionRow key={p.feedUrl}>
              <ListRow artwork={p.artwork} title={p.title} subtitle={p.artist} onClick={() => setOpen(p)} />
            </PanelSectionRow>
          ))
        )}
      </PanelSection>

      <PanelSection title="Find podcasts">
        <PanelSectionRow>
          <TextField
            label="Show name or topic"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") run(() => searchPodcasts(query), `Results for “${query}”`);
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!query.trim()} onClick={() => run(() => searchPodcasts(query), `Results for “${query}”`)}>
            Search
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => run(() => topPodcasts(25), "Top Podcasts")}>
            Browse top charts
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {loading || results ? (
        <PanelSection title={heading}>
          {loading ? <PanelSectionRow><Spinner style={{ height: 32 }} /></PanelSectionRow> : null}
          {!loading && results?.length === 0 ? <PanelSectionRow><div>No podcasts found.</div></PanelSectionRow> : null}
          {!loading &&
            results?.map((p) => (
              <PanelSectionRow key={p.feedUrl}>
                <ListRow artwork={p.artwork} title={p.title} subtitle={p.artist} onClick={() => setOpen(p)} />
              </PanelSectionRow>
            ))}
        </PanelSection>
      ) : null}

    </>
  );
}
