import { callable } from "@decky/api";
import { parseFeed } from "./feed";

export interface Podcast {
  collectionId: number;
  title: string;
  artist: string;
  artwork: string;
  feedUrl: string;
  genre?: string;
}

export interface Episode {
  guid: string;
  title: string;
  url: string;
  mime: string;
  published: number;
  duration: number;
  description: string;
  artwork: string;
  position: number;
}

export interface Feed {
  title: string;
  author: string;
  artwork: string;
  description: string;
  episodes: Episode[];
}

export interface Song {
  id: string;
  title: string;
  artist: string;
  album: string;
  artwork: string;
  previewUrl: string;
  duration: number;
}

export interface Settings {
  country: string;
  subscriptions: Podcast[];
  volume: number;
  playbackRate: number;
  musicDeveloperToken: string;
  musicUserToken: string;
}

export const getSettings = callable<[], Settings>("get_settings");
export const setSetting = callable<[key: keyof Settings, value: unknown], boolean>("set_setting");

export const searchPodcasts = callable<[term: string, limit?: number], Podcast[]>("search_podcasts");
export const topPodcasts = callable<[limit?: number], Podcast[]>("top_podcasts");
export const fetchFeed = callable<[feedUrl: string], string>("fetch_feed");
export const getProgress = callable<[guids: string[]], Record<string, number>>("get_progress");

export const getSubscriptions = callable<[], Podcast[]>("get_subscriptions");
export const subscribe = callable<[podcast: Podcast], Podcast[]>("subscribe");
export const unsubscribe = callable<[feedUrl: string], Podcast[]>("unsubscribe");
export const saveProgress = callable<[guid: string, seconds: number], boolean>("save_progress");

/** Fetch a feed through the backend, parse it here, and attach resume positions. */
export async function loadFeed(feedUrl: string, limit = 60): Promise<Feed> {
  const feed = parseFeed(await fetchFeed(feedUrl), limit);
  const progress = await getProgress(feed.episodes.map((e) => e.guid));
  for (const ep of feed.episodes) ep.position = progress[ep.guid] ?? 0;
  return feed;
}

export const searchSongs = callable<[term: string, limit?: number], Song[]>("search_songs");

export interface Diagnostics {
  backend: string;
  python: string;
  platform: string;
  settingsPath: string;
  caCerts: number;
  appleReachable: boolean;
  appleError?: string;
  importErrors: Record<string, string>;
}

export const getDiagnostics = callable<[], Diagnostics>("get_diagnostics");

/** Reject if the backend doesn't answer, so the UI never waits forever. */
export function withTimeout<T>(p: Promise<T>, ms = 10000, what = "Backend"): Promise<T> {
  return Promise.race([
    p,
    new Promise<T>((_, reject) =>
      setTimeout(() => reject(new Error(`${what} did not respond within ${ms / 1000}s`)), ms),
    ),
  ]);
}
