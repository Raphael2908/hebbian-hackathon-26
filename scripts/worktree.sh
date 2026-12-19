#!/usr/bin/env bash
# Give a second agent on this laptop its own copy of the repo, so two agents
# never edit the same files. Each copy shares your .env and syncs to main as usual.
#
#   ./scripts/worktree.sh voice           creates ../<repo>-voice
#   ./scripts/worktree.sh --done voice    removes it once its work is synced
set -euo pipefail

root="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
main_root="$(dirname "$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)")"
die() { echo "worktree: $*" >&2; exit 1; }

if [ "${1:-}" = "--done" ]; then
  name="${2:-}"; [ -n "$name" ] || die "usage: ./scripts/worktree.sh --done NAME"
  dest="$(dirname "$main_root")/$(basename "$main_root")-$name"
  [ -d "$dest" ] || die "no copy at $dest"
  [ -z "$(git -C "$dest" status --porcelain)" ] ||
    die "$dest has unsaved work. Run ./scripts/sync.sh \"message\" in it first."
  [ "$(git -C "$dest" rev-list --count origin/main..HEAD)" = 0 ] ||
    die "$dest has commits that are not on main. Run ./scripts/sync.sh in it first."
  git -C "$main_root" worktree remove "$dest"
  git -C "$main_root" branch -D "wt/$name" >/dev/null
  echo "worktree: removed $dest"
  exit 0
fi

name="${1:-}"; [ -n "$name" ] || die "usage: ./scripts/worktree.sh NAME"
dest="$(dirname "$main_root")/$(basename "$main_root")-$name"
[ -e "$dest" ] && die "$dest already exists"

git -C "$main_root" fetch --quiet origin main 2>/dev/null || true
git -C "$main_root" worktree add --quiet -b "wt/$name" "$dest" origin/main
[ -f "$main_root/.env" ] && ln -s "$main_root/.env" "$dest/.env"
(cd "$dest" && uv sync --quiet)
echo "worktree: ready at $dest"
echo "worktree: start your agent there. ./scripts/sync.sh works the same and lands on main."
