#!/usr/bin/env bash
# Rebuild the `media` branch as a single orphan commit holding only media of items not yet fully published
# (state != published, or reel story not yet posted). Keeps the repository small.
set -euo pipefail
git fetch -q --depth=1 origin media || { echo "no media branch"; exit 0; }
base=$(git rev-parse FETCH_HEAD)
keep=$(python3 - <<'PY'
import glob, json
for p in glob.glob("queue/*.json"):
    it = json.load(open(p, encoding="utf-8"))
    done = it.get("state") == "published" and (it.get("type","reel") != "reel" or it.get("story_id") or it.get("story_error") or not it.get("story", True))
    if not done: print(it["id"])
PY
)
all=$(git ls-tree --name-only FETCH_HEAD media/ | sed 's#media/##')
stale=$(comm -13 <(echo "$keep" | sort) <(echo "$all" | sort) || true)
[ -z "$stale" ] && { echo "nothing to prune"; exit 0; }
echo "pruning: $stale"
tmp=$(mktemp -d); export GIT_INDEX_FILE="$tmp/index"
git read-tree --empty
for id in $keep; do git ls-tree -r FETCH_HEAD "media/$id" | git update-index --index-info; done
tree=$(git write-tree)
commit=$(echo "media: prune published items" | git commit-tree "$tree")
# only replace the branch if nobody added media since we fetched it
git push --force-with-lease="refs/heads/media:$base" origin "$commit:refs/heads/media" || echo "media changed meanwhile; prune next pass"
