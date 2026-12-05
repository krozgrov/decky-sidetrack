#!/usr/bin/env python3
"""Build SideTracks' Apple MusicKit developer token into dist/index.js.

Run by the release workflow after `pnpm build`. Reads the MusicKit key from
environment variables (GitHub Actions secrets), never from a file in the repo:

    MUSICKIT_KEY_P8   contents of AuthKey_XXXXXXXXXX.p8
    MUSICKIT_KEY_ID   the key's 10-character Key ID
    MUSICKIT_TEAM_ID  the Apple Developer Team ID

Prints only the expiry date, never the token.

    pip install --require-hashes -r tools/requirements-release.txt
    python3 tools/embed_developer_token.py dist/index.js
"""
import os
import sys
import time

import jwt  # pyjwt

PLACEHOLDER = "__SIDETRACKS_DEVELOPER_TOKEN__"
VALID_SECONDS = 180 * 86400  # Apple allows up to ~182 days


def main() -> int:
    bundle = sys.argv[1] if len(sys.argv) > 1 else "dist/index.js"
    key, key_id, team_id = (os.environ.get(n, "").strip() for n in ("MUSICKIT_KEY_P8", "MUSICKIT_KEY_ID", "MUSICKIT_TEAM_ID"))
    if not (key and key_id and team_id):
        print("MusicKit secrets not set: building without Apple Music sign-in.")
        return 0

    now = int(time.time())
    token = jwt.encode(
        {"iss": team_id, "iat": now, "exp": now + VALID_SECONDS},
        key,
        algorithm="ES256",
        headers={"kid": key_id},
    )
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{token}")

    with open(bundle, encoding="utf-8") as f:
        code = f.read()
    if code.count(PLACEHOLDER) != 1:
        print(f"Expected the token placeholder once in {bundle}, found {code.count(PLACEHOLDER)}", file=sys.stderr)
        return 1
    with open(bundle, "w", encoding="utf-8") as f:
        f.write(code.replace(PLACEHOLDER, token))

    expires = time.strftime("%Y-%m-%d", time.gmtime(now + VALID_SECONDS))
    print(f"Apple Music developer token built in, valid until {expires}.")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"Apple Music developer token valid until **{expires}**. Publish a release before then.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
