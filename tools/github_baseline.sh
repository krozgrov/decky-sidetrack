#!/usr/bin/env bash
# Applies a security and merge baseline to one or more GitHub repositories.
# Works for any repo you own; project-specific settings live in configure_github.sh.
#
#     bash tools/github_baseline.sh owner/repo [owner/repo ...]
#
# What it sets:
#   - Merging: squash only, PR title as commit title, auto-delete merged branches,
#     allow auto-merge and "Update branch".
#   - Security: secret scanning and push protection (plus non-provider patterns
#     where the account has GitHub Secret Protection),
#     Dependabot alerts and security updates, private vulnerability reporting.
#   - Actions: read-only GITHUB_TOKEN, Actions may not approve PRs, outside
#     contributors' first runs need approval. Full-SHA pinning of actions is
#     required when every workflow already pins its actions (otherwise it is
#     left off and the unpinned ones are listed, so CI keeps working).
#   - Branch protection: if the default branch has no ruleset and no classic
#     protection, adds ruleset "Protect default branch" (no deletion, no force-push).
#     Existing rules are never changed or weakened.
# Some features need a public repo or GitHub Pro; those steps are skipped with a note.
# Safe to run again: every step sets the same values.
set -uo pipefail

api() { gh api -H "Accept: application/vnd.github+json" "$@" >/dev/null 2>&1; }
ok() { printf '  ✓ %s\n' "$*"; }
skip() { printf '  – %s\n' "$*"; }

# Lists `uses:` references in the repo's workflows that are not pinned to a full commit SHA.
unpinned_actions() {
  local repo=$1 sha path
  gh api "repos/$repo/git/trees/HEAD?recursive=1" 2>/dev/null \
    --jq '.tree[] | select(.type=="blob" and (.path | test("^\\.github/workflows/[^/]+\\.ya?ml *$"))) | "\(.sha) \(.path)"' |
    while read -r sha path; do
      gh api "repos/$repo/git/blobs/$sha" --jq .content 2>/dev/null | base64 --decode 2>/dev/null |
        grep -E '^[[:space:]]*-?[[:space:]]*uses:' |
        sed -E 's/[[:space:]]+#.*//; s/.*uses:[[:space:]]*//; s/["'\'']//g; s/[[:space:]]+$//' |
        grep -vE '^\./|^docker://|@[0-9a-f]{40}$' | sed "s|^|$path: |"
    done
}

baseline() {
  local repo=$1 info visibility branch
  info=$(gh api "repos/$repo" --jq '"\(.visibility) \(.default_branch)"') || { echo "✗ $repo: not found"; return 1; }
  read -r visibility branch <<<"$info"
  echo "• $repo ($visibility, default branch $branch)"

  api -X PATCH "repos/$repo" \
    -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false \
    -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY \
    -F delete_branch_on_merge=true -F allow_auto_merge=true -F allow_update_branch=true &&
    ok "merging: squash only, PR title, auto-delete branches" || skip "merging settings failed"

  api -X PUT "repos/$repo/vulnerability-alerts" && ok "Dependabot alerts" || skip "Dependabot alerts failed"
  api -X PUT "repos/$repo/automated-security-fixes" && ok "Dependabot security updates" || skip "Dependabot security updates failed"

  api -X PATCH "repos/$repo" --input - <<'JSON'
{"security_and_analysis": {
  "secret_scanning": {"status": "enabled"},
  "secret_scanning_push_protection": {"status": "enabled"},
  "secret_scanning_non_provider_patterns": {"status": "enabled"}
}}
JSON
  # GitHub ignores features the account doesn't have, so read back what took effect.
  local sa
  sa=$(gh api "repos/$repo" --jq '[.security_and_analysis // {} | to_entries[] | select(.value.status=="enabled") | .key] | join(" ")' 2>/dev/null)
  [[ " $sa " == *" secret_scanning_push_protection "* ]] && ok "secret scanning and push protection" ||
    skip "secret scanning not available (private repo without GitHub Secret Protection)"
  [[ " $sa " == *" secret_scanning_non_provider_patterns "* ]] && ok "secret scanning: non-provider patterns" ||
    skip "non-provider patterns not available (needs GitHub Secret Protection)"

  api -X PUT "repos/$repo/private-vulnerability-reporting" && ok "private vulnerability reporting" ||
    skip "private vulnerability reporting not available"

  api -X PUT "repos/$repo/actions/permissions/workflow" \
    -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false &&
    ok "Actions: read-only token, cannot approve PRs" || skip "Actions token settings failed"
  api -X PUT "repos/$repo/actions/permissions/fork-pr-contributor-approval" -f approval_policy=all_external_contributors &&
    ok "Actions: outside contributors need approval" || skip "outside-contributor approval not available"

  local unpinned
  unpinned=$(unpinned_actions "$repo")
  if [[ -z "$unpinned" ]]; then
    api -X PUT "repos/$repo/actions/permissions" -F enabled=true -f allowed_actions=all -F sha_pinning_required=true &&
      ok "Actions: full-SHA pinning required" || skip "SHA pinning setting failed"
  else
    skip "SHA pinning left off; pin these first:"
    sed 's/^/        /' <<<"$unpinned"
  fi

  local rulesets classic=no
  rulesets=$(gh api "repos/$repo/rulesets" --jq 'length' 2>/dev/null) || rulesets=error
  gh api "repos/$repo/branches/$branch/protection" >/dev/null 2>&1 && classic=yes
  if [[ "$rulesets" == error ]]; then
    skip "rulesets not available (private repo needs GitHub Pro)"
  elif [[ "$rulesets" != 0 || "$classic" == yes ]]; then
    ok "branch protection already in place (left unchanged)"
  else
    api -X POST "repos/$repo/rulesets" --input - <<'JSON' && ok "ruleset \"Protect default branch\": no deletion, no force-push" || skip "ruleset creation failed"
{"name": "Protect default branch", "target": "branch", "enforcement": "active",
 "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
 "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}]}
JSON
  fi
}

if [[ $# -eq 0 ]]; then
  echo "usage: $0 owner/repo [owner/repo ...]" >&2
  exit 2
fi
for repo in "$@"; do baseline "$repo"; done
