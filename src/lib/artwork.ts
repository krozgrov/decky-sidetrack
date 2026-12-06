/* eslint-disable @typescript-eslint/no-explicit-any */

/**
 * Turn Apple's artwork template into a real image URL.
 *
 * Apple Music API and MusicKit artwork URLs are templates such as
 * `…/{w}x{h}bb.jpg` or `…/{w}x{h}{c}.{f}`. Any placeholder left in makes the
 * image request 404 and the artwork shows as a grey box.
 */
export function formatArtwork(art: any, size = 300): string {
  const url = typeof art === "string" ? art : art?.url;
  if (!url) return "";
  return String(url)
    .replace(/\{w\}/g, String(size))
    .replace(/\{h\}/g, String(size))
    .replace(/\{c\}/g, "bb")
    .replace(/\{f\}/g, "jpg");
}
