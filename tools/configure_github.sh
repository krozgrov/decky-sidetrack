#!/usr/bin/env bash
# Applies Sidetrack's GitHub repository settings: merge rules, security features,
# Actions permissions, the "release" environment and the main-branch ruleset.
#
# Run it on your own computer with the GitHub CLI logged in as the repo owner:
#     gh auth login        # once
#     bash tools/configure_github.sh
# Safe to run again: every step sets the same values.
set -euo pipefail
REPO="${REPO:-krozgrov/decky-sidetrack}"
api() { gh api -H "Accept: application/vnd.github+json" "$@" >/dev/null; }
step() { printf '• %s\n' "$*"; }

step "Merging: squash only, PR title as commit title, auto-delete merged branches, allow auto-merge"
api -X PATCH "repos/$REPO" \
  -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false \
  -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY \
  -F delete_branch_on_merge=true -F allow_auto_merge=true -F allow_update_branch=true \
  -F has_wiki=false -F has_projects=false

step "Security: secret scanning + push protection, Dependabot alerts and security updates, private vulnerability reporting"
api -X PATCH "repos/$REPO" --input - <<'JSON'
{"security_and_analysis": {
  "secret_scanning": {"status": "enabled"},
  "secret_scanning_push_protection": {"status": "enabled"}
}}
JSON
api -X PUT "repos/$REPO/vulnerability-alerts"
api -X PUT "repos/$REPO/automated-security-fixes"
api -X PUT "repos/$REPO/private-vulnerability-reporting"

step "Actions: read-only GITHUB_TOKEN by default, Actions may not approve pull requests"
api -X PUT "repos/$REPO/actions/permissions/workflow" \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false
step "Actions: outside contributors' first workflow runs need approval"
api -X PUT "repos/$REPO/actions/permissions/fork-pr-contributor-approval" -f approval_policy=all_external_contributors || true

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
