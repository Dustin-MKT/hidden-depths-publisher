#!/usr/bin/env bash
# Usage: ./add_media.sh <ID> <file> [file...]
# Adds files under media/<ID>/ on the orphan `media` branch (keeps existing media). Retries once if the branch moved.
set -euo pipefail
id="$1"; shift
for attempt in 1 2 3; do
  parent=""
  if git fetch -q --depth=1 origin media 2>/dev/null; then parent=$(git rev-parse FETCH_HEAD); fi
  idx=$(mktemp); export GIT_INDEX_FILE="$idx"
  if [ -n "$parent" ]; then git read-tree "$parent"; else git read-tree --empty; fi
  for f in "$@"; do h=$(git hash-object -w "$f"); git update-index --add --cacheinfo "100644,$h,media/$id/$(basename "$f")"; done
  tree=$(git write-tree); unset GIT_INDEX_FILE; rm -f "$idx"
  if [ -n "$parent" ]; then c=$(echo "media: $id" | git commit-tree "$tree" -p "$parent"); else c=$(echo "media: $id" | git commit-tree "$tree"); fi
  if git push -q origin "$c:refs/heads/media"; then
    echo "media/$id uploaded:"; git ls-tree --name-only "$c" "media/$id/"; exit 0; fi
  echo "push rejected (attempt $attempt), retrying"; sleep 3
done
echo "FAILED to upload media for $id" >&2; exit 1
