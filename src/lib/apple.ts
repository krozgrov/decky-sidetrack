/**
 * Apple's public catalog services, called from the UI through Decky's
 * fetchNoCors. Decky's own backend makes the request, so CORS, TLS
 * certificates and Python modules are not this plugin's problem.
 */
import { fetchNoCors } from "@decky/api";
import type { Podcast, Song } from "./backend";

const ITUNES_SEARCH = "https://itunes.apple.com/search";
const ITUNES_LOOKUP = "https://itunes.apple.com/lookup";
const TOP_CHART = (country: string, limit: number) =>
  `https://rss.applemarketingtools.com/api/v2/${country}/podcasts/top/${limit}/podcasts.json`;
const TOP_SONGS = (country: string, limit: number) =>
  `https://rss.applemarketingtools.com/api/v2/${country}/music/most-played/${limit}/songs.json`;

let country = "us";
export const setCountry = (c: string) => {
  country = c || "us";
};

const TIMEOUT_MS = 20000;
const MAX_FEED_CHARS = 20 * 1024 * 1024;

async function get(url: string): Promise<Response> {
  if (!/^https?:\/\//i.test(url)) throw new Error(`Unsupported URL: ${url}`);
  const res = await Promise.race([
    fetchNoCors(url, { method: "GET" }),
    new Promise<never>((_, reject) => setTimeout(() => reject(new Error("Request timed out")), TIMEOUT_MS)),
  ]);
  if (!res.ok) throw new Error(`HTTP ${res.status} from ${new URL(url).host}`);
  return res;
}

const getJson = async <T>(url: string): Promise<T> => (await get(url)).json() as Promise<T>;

/* eslint-disable @typescript-eslint/no-explicit-any */
function toPodcast(r: any): Podcast {
  return {
    collectionId: r.collectionId,
    title: r.collectionName || r.trackName || "",
    artist: r.artistName || "",
    artwork: r.artworkUrl600 || r.artworkUrl100 || "",
    feedUrl: r.feedUrl || "",
    genre: r.primaryGenreName || "",
  };
}

export async function searchPodcasts(term: string, limit = 25): Promise<Podcast[]> {
  if (!term.trim()) return [];
  const q = new URLSearchParams({ media: "podcast", entity: "podcast", term, limit: String(limit), country });
  const data = await getJson<{ results?: any[] }>(`${ITUNES_SEARCH}?${q}`);
  return (data.results ?? []).filter((r) => r.feedUrl).map(toPodcast);
}

export async function topPodcasts(limit = 25): Promise<Podcast[]> {
  const chart = await getJson<{ feed?: { results?: { id: string }[] } }>(TOP_CHART(country, limit));
  const ids = (chart.feed?.results ?? []).map((r) => r.id);
  if (!ids.length) return [];
  const q = new URLSearchParams({ id: ids.join(","), entity: "podcast", country });
  const data = await getJson<{ results?: any[] }>(`${ITUNES_LOOKUP}?${q}`);
  const byId = new Map((data.results ?? []).map((r) => [String(r.collectionId), r]));
  return ids.map((id) => byId.get(id)).filter((r) => r?.feedUrl).map(toPodcast);
}

export async function fetchFeed(feedUrl: string): Promise<string> {
  const text = await (await get(feedUrl)).text();
  if (text.length > MAX_FEED_CHARS) throw new Error("Podcast feed is too large");
  return text;
}

function toSong(r: any): Song {
  return {
    id: String(r.trackId),
    title: r.trackName || "",
    artist: r.artistName || "",
    album: r.collectionName || "",
    artwork: (r.artworkUrl100 || "").replace("100x100", "300x300"),
    previewUrl: r.previewUrl || "",
    duration: Math.floor((r.trackTimeMillis || 0) / 1000),
  };
}

export async function searchSongs(term: string, limit = 25): Promise<Song[]> {
  if (!term.trim()) return [];
  const q = new URLSearchParams({ media: "music", entity: "song", term, limit: String(limit), country });
  const data = await getJson<{ results?: any[] }>(`${ITUNES_SEARCH}?${q}`);
  return (data.results ?? []).map(toSong);
}

/** Apple Music's most-played songs, with 30-second preview URLs. No account needed. */
export async function topSongs(limit = 20): Promise<Song[]> {
  const chart = await getJson<{ feed?: { results?: { id: string }[] } }>(TOP_SONGS(country, limit));
  const ids = (chart.feed?.results ?? []).map((r) => r.id);
  if (!ids.length) return [];
  const q = new URLSearchParams({ id: ids.join(","), country });
  const data = await getJson<{ results?: any[] }>(`${ITUNES_LOOKUP}?${q}`);
  const byId = new Map((data.results ?? []).filter((r) => r.wrapperType === "track").map((r) => [String(r.trackId), r]));
  return ids.map((id) => byId.get(id)).filter((r) => r?.previewUrl).map(toSong);
}

/** Used by Diagnostics. */
export async function checkAppleReachable(): Promise<void> {
  await getJson(`${ITUNES_SEARCH}?${new URLSearchParams({ term: "test", media: "podcast", limit: "1" })}`);
}
