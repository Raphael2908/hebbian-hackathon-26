#!/usr/bin/env bash
# Start a simulated SO-101 (RUA server + MuJoCo) on http://127.0.0.1:8792.
# Press Ctrl-C to stop both. See "Simulator" in README.md for what to install first.
#
#   ./scripts/sim.sh            the arm on an empty floor (RUA's own scene)
#   ./scripts/sim.sh bench      our bench: adds a holder and a part for the arm to hold
#   RUA_CHECKOUT=/path ./scripts/sim.sh     if the RUA checkout isn't at ../rua
#
# The bench scene is scripts/sim_bench.xml. It writes the part's position to
# SIM_DIR/part.json, and scripts/sim_bench.py says how to push on the part.
#
# RUA's own simulator guide (docs/simulation.md) is out of date in v0.2.7 and
# v0.3.0: the server refuses the example server.json. This script writes the
# controller record in the format the server accepts.
set -euo pipefail

RUA_VERSION="v0.3.0"   # keep in step with hebbian-rua in pyproject.toml
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUA_CHECKOUT="${RUA_CHECKOUT:-$(dirname "$REPO_ROOT")/rua}"
SIM_DIR="${SIM_DIR:-/tmp/projectx-sim}"   # keep short: it holds a Unix socket
SCENE="${1:-plain}"

fail() { echo "sim.sh: $*" >&2; exit 1; }

case "$SCENE" in plain|bench) ;; *) fail "unknown scene '$SCENE'. Use: ./scripts/sim.sh [bench]" ;; esac

[ -d "$RUA_CHECKOUT/.git" ] || fail "No RUA checkout at $RUA_CHECKOUT.
  git clone --branch $RUA_VERSION https://github.com/Hebbian-Robotics/rua.git \"$RUA_CHECKOUT\""

# Homebrew's rustup is not on PATH by default.
[ -d /opt/homebrew/opt/rustup/bin ] && export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
for tool in uv cargo protoc; do
  command -v "$tool" >/dev/null || fail "$tool is not installed. See \"Simulator\" in README.md."
done

if [ "$(uname)" = "Darwin" ]; then
  # RUA asks for Apple Clang on macOS. python.org Pythons also need a CA bundle.
  export CC="${CC:-clang}" CXX="${CXX:-clang++}"
  [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ] && export SSL_CERT_FILE=/etc/ssl/cert.pem
fi

cd "$RUA_CHECKOUT"
have="$(git describe --tags --always)"
[ "$have" = "$RUA_VERSION" ] || echo "sim.sh: warning: checkout is at $have, expected $RUA_VERSION (git checkout $RUA_VERSION)" >&2

if curl -s -o /dev/null -m 2 http://127.0.0.1:8792/version; then
  fail "Something is already serving on 127.0.0.1:8792. Stop it first."
fi

[ -f robots/so101/model/robot.urdf ] || uv run rua-dev setup
echo "sim.sh: building the RUA server (a few minutes the first time)..."
uv run cargo build --locked -p livekit-cameras -p hebbian-rua-server

rm -rf "$SIM_DIR"
mkdir -p "$SIM_DIR/work" "$SIM_DIR/config/controllers"
cat > "$SIM_DIR/server.json" <<JSON
{ "files_directory": "$RUA_CHECKOUT/examples/mujoco_sim" }
JSON
cat > "$SIM_DIR/config/controllers/main.json" <<JSON
{
  "controller": "main",
  "revision": 1,
  "provisioning": {
    "deployment": { "mode": "simulator" },
    "arms": {
      "arm": { "source": "profile", "profile": "profiles/single.toml", "profile_arm": "arm" }
    }
  }
}
JSON

target/debug/hebbian-rua-server serve --local-only-no-remote-cameras \
  --config "$SIM_DIR/server.json" \
  --configuration-directory "$SIM_DIR/config" \
  --work-directory "$SIM_DIR/work" \
  --simulator-connect-seconds 120 > "$SIM_DIR/server.log" 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT

for _ in $(seq 1 60); do
  [ -S "$SIM_DIR/work/arm.plant.sock" ] && break
  kill -0 "$server_pid" 2>/dev/null || { tail -5 "$SIM_DIR/server.log" >&2; fail "The server stopped. Full log: $SIM_DIR/server.log"; }
  sleep 0.5
done
[ -S "$SIM_DIR/work/arm.plant.sock" ] || fail "The server did not open the simulator socket. Log: $SIM_DIR/server.log"

echo "sim.sh: server is up (log: $SIM_DIR/server.log). Starting MuJoCo."
echo "sim.sh: ready when 'uv run rua state' shows measured joints. Cameras: sim_overview, sim_wrist."
echo "sim.sh: press Ctrl-C to stop."
if [ "$SCENE" = "bench" ]; then
  echo "sim.sh: bench scene. The part's position is in $SIM_DIR/part.json."
  RUA_SIM_FIXTURE="$RUA_CHECKOUT/examples/mujoco_sim" \
    uv run --locked python "$REPO_ROOT/scripts/sim_bench.py" --socket-directory "$SIM_DIR/work"
else
  uv run --locked python examples/mujoco_sim/run.py --socket-directory "$SIM_DIR/work"
fi
