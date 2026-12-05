#!/usr/bin/env bash
# Applies SideTracks's GitHub repository settings: the shared baseline from
# github_baseline.sh (merge rules, security features, Actions permissions), then
# Pages, the "release" environment and the main-branch ruleset with required checks.
#
# Run it on your own computer with the GitHub CLI logged in as the repo owner:
#     gh auth login        # once
#     bash tools/configure_github.sh
# Safe to run again: every step sets the same values.
set -euo pipefail
REPO="${REPO:-krozgrov/decky-sidetracks}"
api() { gh api -H "Accept: application/vnd.github+json" "$@" >/dev/null; }
step() { printf '• %s\n' "$*"; }

step "Baseline: merging, security features, Actions permissions (tools/github_baseline.sh)"
bash "$(dirname "$0")/github_baseline.sh" "$REPO"

step "Wiki and projects: off"
api -X PATCH "repos/$REPO" -F has_wiki=false -F has_projects=false

step "Pages: publish from GitHub Actions (phone sign-in page)"
api -X POST "repos/$REPO/pages" -f build_type=workflow 2>/dev/null || api -X PUT "repos/$REPO/pages" -f build_type=workflow

step "Environment \"release\": only main and v* tags may use it (holds the MusicKit key)"
api -X PUT "repos/$REPO/environments/release" --input - <<'JSON'
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
for pattern in main 'v*'; do
  type=branch; [[ "$pattern" == v* ]] && type=tag
  gh api "repos/$REPO/environments/release/deployment-branch-policies" --jq ".branch_policies[] | select(.name==\"$pattern\") | .id" | grep -q . ||
    api -X POST "repos/$REPO/environments/release/deployment-branch-policies" -f name="$pattern" -f type="$type"
done

step "Ruleset \"Protect main\": pull requests only, required checks, no force-push or deletion, linear history"
RULESET=$(cat <<'JSON'
{
  "name": "Protect main",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}],
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "required_linear_history"},
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": true,
      "require_code_owner_review": false,
      "require_last_push_approval": false,
      "required_review_thread_resolution": true,
      "allowed_merge_methods": ["squash"]}},
    {"type": "required_status_checks", "parameters": {
      "strict_required_status_checks_policy": true,
      "required_status_checks": [
        {"context": "build"}, {"context": "ruff"}, {"context": "secrets"},
        {"context": "dependency-audit"}, {"context": "analyze (javascript-typescript)"},
        {"context": "analyze (python)"}, {"context": "analyze (actions)"}]}}
  ]
}
JSON
)
id=$(gh api "repos/$REPO/rulesets" --jq '.[] | select(.name=="Protect main") | .id')
if [[ -n "$id" ]]; then api -X PUT "repos/$REPO/rulesets/$id" --input - <<<"$RULESET"
else api -X POST "repos/$REPO/rulesets" --input - <<<"$RULESET"; fi

echo
echo "Done. Still to do by hand (secrets can't be set safely from a script you share):"
echo "  Settings → Environments → release → add secrets MUSICKIT_KEY_P8, MUSICKIT_KEY_ID, MUSICKIT_TEAM_ID"
