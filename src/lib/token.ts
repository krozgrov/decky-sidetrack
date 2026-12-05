/**
 * The Apple MusicKit developer token that identifies SideTracks to Apple.
 *
 * Release builds replace the placeholder below with a fresh token made from the
 * MusicKit key in GitHub Actions secrets (see tools/embed_developer_token.py and
 * docs/DEVELOPMENT.md). Users never see or enter it. Local and test builds keep the
 * placeholder, so Apple Music sign-in is unavailable unless `musicDeveloperToken`
 * is set by hand in settings.json (developers only).
 */
const EMBEDDED = "__SIDETRACKS_DEVELOPER_TOKEN__";

const embedded = (): string => (EMBEDDED.startsWith("__SIDETRACKS") ? "" : EMBEDDED);

/** The token to use: a developer's settings.json override first, then the built-in one. */
export function developerToken(override?: string): string {
  return override?.trim() || embedded();
}
