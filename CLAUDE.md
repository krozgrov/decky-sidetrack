# Repository conventions

## Branches
Name branches `<type>/<short-kebab-description>`, using Conventional Commits types:
`feat/`, `fix/`, `chore/`, `docs/`, `refactor/`, `test/`, `ci/`, `build/`, `perf/`.
Examples: `feat/qr-sign-in`, `fix/feed-timeout`, `chore/repo-standards`.
Never use a `claude/` prefix.

## Commits and pull requests
Commit messages and PR titles follow [Conventional Commits](https://www.conventionalcommits.org/):
`<type>(<optional scope>): <summary>`, e.g. `feat(podcasts): add download for offline play`.
Dependabot uses `chore(deps)` and `chore(actions)`.

## Releases
Tag `main` with `vX.Y.Z` (matching `version` in package.json). The Build workflow then
attaches `decky-apple-music.zip` to a GitHub Release.

## Checks before opening a PR
- `pnpm typecheck && pnpm build`
- `python -m unittest discover tests`
- `ruff check .`
