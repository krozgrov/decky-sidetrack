#!/usr/bin/env python3
"""Generate an Apple MusicKit developer token (JWT) on your PC.

Requires an Apple Developer account with a MusicKit key:
  developer.apple.com → Certificates, IDs & Profiles → Keys → "+" → enable MusicKit
Download the .p8 file and note its Key ID and your Team ID.

    pip install "pyjwt[crypto]"
    python3 generate_developer_token.py --team-id ABCDE12345 --key-id XYZ987 --key AuthKey_XYZ987.p8

For testing only: put the printed token in settings.json as "musicDeveloperToken".
Release builds make their own (tools/embed_developer_token.py). Tokens are valid for up
to 180 days (Apple's maximum). Never share the .p8 file or commit it to git.
"""
import argparse
import time

import jwt  # pyjwt

MAX_AGE = 15777000  # ~182 days, Apple's limit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team-id", required=True)
    ap.add_argument("--key-id", required=True)
    ap.add_argument("--key", required=True, help="path to AuthKey_XXXX.p8")
    ap.add_argument("--days", type=int, default=180)
    args = ap.parse_args()

    with open(args.key, "r", encoding="utf-8") as f:
        private_key = f.read()
    now = int(time.time())
    exp = now + min(args.days * 86400, MAX_AGE)
    token = jwt.encode(
        {"iss": args.team_id, "iat": now, "exp": exp},
        private_key,
        algorithm="ES256",
        headers={"kid": args.key_id},
    )
    print(token)


if __name__ == "__main__":
    main()
