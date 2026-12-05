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
Bump `version` in package.json in a PR (e.g. `chore: release v0.2.0`) and merge it. The Build
workflow on `main` sees a version with no release yet, creates tag `vX.Y.Z` and publishes a
GitHub Release with `decky-apple-music.zip`. Pushing a `vX.Y.Z` tag by hand also works.

## Checks before opening a PR
- `pnpm typecheck && pnpm build`
- `python -m unittest discover tests`
- `ruff check .`
