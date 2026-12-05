import { callable } from "@decky/api";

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
export const getEpisodes = callable<[feedUrl: string, limit?: number], Feed>("get_episodes");

export const getSubscriptions = callable<[], Podcast[]>("get_subscriptions");
export const subscribe = callable<[podcast: Podcast], Podcast[]>("subscribe");
export const unsubscribe = callable<[feedUrl: string], Podcast[]>("unsubscribe");
export const saveProgress = callable<[guid: string, seconds: number], boolean>("save_progress");

export const searchSongs = callable<[term: string, limit?: number], Song[]>("search_songs");
