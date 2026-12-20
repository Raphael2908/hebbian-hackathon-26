#!/usr/bin/env bash
# Run one command against the real arm in Hebbian RUA Cloud.
#
#   ./scripts/real_arm.sh uv run scripts/check_env.py
#   ./scripts/real_arm.sh uv run python -m projectx.hold --jaws-only --real-arm
#
# Sign in once first with: uv run rua auth login
#
# Our Python code needs RUA_API_URL, RUA_ROBOT and RUA_API_TOKEN to reach the cloud arm.
# This sets all three for the one command, with a token that lasts under an hour, so no
# long-lived token has to sit in .env. The token is never printed.
set -euo pipefail

API="${RUA_API_URL:-https://api.hebbianrobotics.com}"

fail() { echo "real_arm.sh: $*" >&2; exit 1; }

[ $# -gt 0 ] || fail "give it a command to run. See the top of this file."

robots="$(uv run rua arms robots 2>/dev/null)" \
  || fail "can't list robots. Sign in with: uv run rua auth login"
robot="${RUA_ROBOT:-$(python3 -c 'import json, sys
robots = json.load(sys.stdin)
print(robots[0]["id"] if len(robots) == 1 else "")' <<<"$robots")}"
[ -n "$robot" ] || fail "more than one robot, or none. Pick one: RUA_ROBOT=ID ./scripts/real_arm.sh ..."

token="$(uv run rua auth token --api-url "$API" 2>/dev/null \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')" \
  || fail "can't get a token. Sign in with: uv run rua auth login"

echo "real_arm.sh: this command reaches the REAL arm at $API." >&2
RUA_API_URL="$API" RUA_ROBOT="$robot" RUA_API_TOKEN="$token" exec "$@"
