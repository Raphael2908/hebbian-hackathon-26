#!/usr/bin/env bash
# Reach the arm's RUA server on the Raspberry Pi from this laptop.
#
#   ./scripts/pi_tunnel.sh USER@PI_ADDRESS
#
# RUA's server only takes calls from its own computer. This opens an SSH tunnel, so
# the Pi's server answers at http://127.0.0.1:8792 on this laptop, the address the
# simulator normally uses. Leave it running and work in another terminal. Ctrl+C
# closes it.
#
# Use this only if the organisers gave us a login for the Pi. The usual route is RUA
# Cloud: see "Connect to an arm" in README.md.
#
# If the Pi's server listens on another port, set PI_PORT (default 8792). The server
# checks that it is called on its own port number, so the tunnel uses the same number
# on this laptop.
set -euo pipefail

PORT="${PI_PORT:-8792}"
target="${1:-}"
if [ -z "$target" ] || [ "${target#-}" != "$target" ]; then
  echo "usage: ./scripts/pi_tunnel.sh USER@PI_ADDRESS    for example pi@192.168.1.42" >&2
  exit 2
fi

if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "tunnel: port $PORT is already in use on this laptop." >&2
  echo "tunnel: stop the simulator (./scripts/sim.sh) or the other tunnel first." >&2
  exit 1
fi

echo "tunnel: opening to $target. The Pi's RUA server will answer at http://127.0.0.1:$PORT."
if [ "$PORT" = "8792" ]; then
  echo "tunnel: keep RUA_API_URL, RUA_ROBOT and RUA_API_TOKEN commented out in .env."
else
  echo "tunnel: put RUA_API_URL=http://127.0.0.1:$PORT in .env. Leave RUA_API_TOKEN out."
fi
echo "tunnel: in another terminal, run: uv run scripts/check_env.py"
echo "tunnel: this is the REAL arm. Our app needs --real-arm and a person watching it."
echo "tunnel: leave this running. Ctrl+C closes it."
exec ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 \
  -L "$PORT:127.0.0.1:$PORT" "$target"
