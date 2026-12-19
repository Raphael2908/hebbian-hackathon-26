#!/usr/bin/env bash
# Save your work and share it with the team in one step. All work lands on main.
#
#   ./scripts/sync.sh "Add the voice lane"      commit everything, then pull and push
#   ./scripts/sync.sh "Fix prompt" projectx/voice   commit only these paths
#   ./scripts/sync.sh                            just get everyone else's work
#
# Before committing it formats and quick-checks the Python files you changed
# (about a second). It never force-pushes and never throws work away.
# Works with bash 3.2 (the macOS default).
set -euo pipefail

cd "$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"

say() { echo "sync: $*"; }
die() { echo "sync: $*" >&2; exit 1; }

MAX_FILE_MB=20
msg="${1:-}"
[ $# -gt 0 ] && shift

# Some laptops have no git credentials for HTTPS but are signed in to the GitHub CLI.
use_gh=0
case "$(git remote get-url origin)" in
  https://github.com/*) command -v gh >/dev/null && gh auth token >/dev/null 2>&1 && use_gh=1 ;;
esac
git_net() {
  if [ "$use_gh" = 1 ]; then
    git -c credential.helper= -c credential.helper='!gh auth git-credential' "$@"
  else
    git "$@"
  fi
}

rebasing() {
  local dir
  dir="$(git rev-parse --git-dir)"
  [ -d "$dir/rebase-merge" ] || [ -d "$dir/rebase-apply" ]
}

conflict_help() {
  echo "sync: your work and a teammate's changed the same lines in:" >&2
  git diff --name-only --diff-filter=U | sed 's/^/sync:   /' >&2
  cat >&2 <<'HELP'
sync: Your commit is safe. To finish:
sync:   1. Open each file, keep both sides' intent, delete the <<<<<<< ======= >>>>>>> lines.
sync:      For uv.lock, don't edit it: run  git checkout --ours uv.lock && uv lock
sync:   2. git add -A && GIT_EDITOR=true git rebase --continue
sync:   3. ./scripts/sync.sh
sync: To back out instead: git rebase --abort   (your commit stays, nothing is pushed)
HELP
  exit 1
}

# During a rebase "ours" is the team's version. If uv.lock is the only conflict,
# take theirs and let uv add our packages back from pyproject.toml.
resolve_lock_only() {
  [ "$(git diff --name-only --diff-filter=U)" = "uv.lock" ] || return 1
  git checkout --ours -- uv.lock
  uv lock --quiet || return 1
  git add uv.lock
  GIT_EDITOR=true git rebase --continue >/dev/null 2>&1 || true
  say "uv.lock clashed with a teammate's packages. Rebuilt it with both."
}

[ -n "$(git config user.name)" ] && [ -n "$(git config user.email)" ] ||
  die "git doesn't know who you are yet. Run: git config --global user.name \"Your Name\" && git config --global user.email \"you@example.com\""

rebasing && die "a rebase is half done. Run 'git status', finish it (see above), then run this again."

before="$(git rev-parse HEAD)"

# 1. Commit.
if [ -n "$msg" ]; then
  if [ $# -gt 0 ]; then git add -A -- "$@"; else git add -A; fi

  changed_py=()
  while IFS= read -r file; do
    [ -n "$file" ] && changed_py+=("$file")
  done < <(git diff --cached --name-only --diff-filter=ACMR -- '*.py')
  if [ ${#changed_py[@]} -gt 0 ]; then
    uv run --quiet ruff format --quiet "${changed_py[@]}" || true
    uv run --quiet ruff check --quiet "${changed_py[@]}" ||
      die "the quick check found broken Python (above). Fix it, then run this again. Nothing was committed."
    git add -- "${changed_py[@]}"
  fi

  while IFS= read -r file; do
    [ -f "$file" ] || continue
    size_mb=$(( $(wc -c < "$file") / 1048576 ))
    [ "$size_mb" -lt "$MAX_FILE_MB" ] ||
      die "$file is ${size_mb} MB. That's too big for git. Share it another way, then: git rm --cached \"$file\""
  done < <(git diff --cached --name-only --diff-filter=ACMR)

  if git diff --cached -U0 | grep -E '^\+' | grep -Eq 'sk-[A-Za-z0-9_-]{20,}'; then
    die "a staged file seems to hold an OpenAI key (sk-...). Keys belong in .env only. Remove it, then run this again."
  fi

  if git diff --cached --quiet; then
    say "nothing new to commit."
  else
    git commit --quiet -m "$msg"
    say "committed: $msg"
  fi
elif ! git diff --quiet || ! git diff --cached --quiet; then
  say "you have uncommitted changes. They stay as they are. Pass a message to commit them."
fi

# 2. Pull the team's work under ours, then push. Retry if someone pushed meanwhile.
known="$(git rev-parse origin/main)"
mine=0
for attempt in 1 2 3 4 5; do
  if ! git_net pull --quiet --rebase --autostash origin main >/dev/null 2>&1; then
    tries=0
    while rebasing && [ "$tries" -lt 10 ] && resolve_lock_only; do tries=$((tries + 1)); done
    if rebasing; then conflict_help; fi
    git_net fetch --quiet origin main 2>/dev/null ||
      die "could not reach GitHub. Your work is committed here. Check the network, then run this again."
    git merge-base --is-ancestor origin/main HEAD ||
      die "could not pull the team's work. Run 'git status' to see why."
  fi
  ahead="$(git rev-list --count origin/main..HEAD)"
  [ "$ahead" = 0 ] && break
  if push_error="$(git_net push --quiet origin HEAD:main 2>&1)"; then
    mine="$ahead"
    say "pushed $ahead commit(s) to main."
    break
  fi
  if [ "$attempt" = 5 ]; then
    echo "$push_error" >&2
    die "could not push after 5 tries (git's message is above). Your work is committed here."
  fi
  say "a teammate pushed first. Pulling again (try $((attempt + 1)) of 5)."
done

# 3. Keep packages in step if the team changed them.
after="$(git rev-parse HEAD)"
if [ "$before" != "$after" ] && ! git diff --quiet "$before" "$after" -- pyproject.toml uv.lock; then
  say "packages changed. Running uv sync."
  uv sync --quiet
fi

from_team=$(( $(git rev-list --count "$known..origin/main") - mine ))
if [ "$from_team" -gt 0 ]; then
  say "got $from_team new commit(s) from the team:"
  git log --format='sync:   %h %an: %s' -8 "$known..origin/main~$mine"
fi
[ "$from_team" -gt 0 ] || say "nothing new from the team."
say "done. main is at $(git rev-parse --short origin/main)."
