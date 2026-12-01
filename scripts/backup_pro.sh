#!/bin/bash
# Back up the private Pro material. `pro/` is its own git checkout of the PRIVATE repository
# (twoshoelabs/chainsfromchina-pro); the public repository ignores it. This commits whatever changed
# there and pushes it, so the Pro files are never held on this machine alone. Called from deploy.sh
# after the public push. Never fatal: a failed backup must not fail a deploy or a daily run.
set -uo pipefail
cd "$(dirname "$0")/../pro" 2>/dev/null || { echo "backup_pro: no pro/ folder, nothing to back up"; exit 0; }
[ -d .git ] || { echo "backup_pro: pro/ is not a git checkout, nothing to back up"; exit 0; }
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git -c user.name="Twoshoe Labs" -c user.email="hello@twoshoelabs.com" \
    commit -q -m "Update $(TZ=America/New_York date +%F)" || { echo "backup_pro: commit failed"; exit 0; }
fi
if [ -n "$(git log origin/main..HEAD --oneline 2>/dev/null)" ] || ! git rev-parse -q --verify origin/main >/dev/null; then
  if git -c http.version=HTTP/1.1 push -q origin main 2>/dev/null; then
    echo "backed up pro/ to the private repository"
  else
    echo "WARNING: could not push pro/ to the private repository (offline?) — it will retry on the next deploy"
  fi
fi
exit 0
