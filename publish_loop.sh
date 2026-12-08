#!/usr/bin/env bash
# One publish pass every 20 minutes for LOOP_SECONDS (default 5.5 h).
# Each pass: pull → publisher.py → prune media → save queue state.
# Also triggers the insights workflow around 07:10 and 17:10 Vietnam time
# when the latest page snapshot is more than 2 hours old.
set -u
git config user.name "hidden-depths-bot"; git config user.email "bot@users.noreply.github.com"
END=$((SECONDS + ${LOOP_SECONDS:-19800}))

save_state() {
  git add queue || true
  if ! git diff --cached --quiet; then
    git commit -q -m "publisher: update queue state [skip ci]"
    git push -q || (git pull -q --rebase && git push -q) || echo "push failed"
  fi
}

maybe_insights() {
  local hm last age
  hm=$(TZ=Asia/Ho_Chi_Minh date +%H%M)
  if { [ "$hm" -ge 0705 ] && [ "$hm" -lt 0745 ]; } || { [ "$hm" -ge 1705 ] && [ "$hm" -lt 1745 ]; }; then
    last=$(tail -1 insights/page_history.csv 2>/dev/null | cut -d, -f1)
    age=999999
    [ -n "$last" ] && age=$(( $(date +%s) - $(TZ=Asia/Ho_Chi_Minh date -d "$last" +%s 2>/dev/null || echo 0) ))
    if [ "$age" -gt 7200 ]; then
      echo "$(date -u +%FT%TZ) dispatching insights (last snapshot $last)"
      gh api -X POST "repos/${GITHUB_REPOSITORY}/actions/workflows/insights.yml/dispatches" -f ref=main || true
      sleep 120; git pull -q --rebase || true
    fi
  fi
}

while :; do
  git pull -q --rebase || true
  python publisher.py || echo "publisher pass failed"
  ./prune_media.sh || true
  save_state
  maybe_insights
  [ $SECONDS -ge $END ] && break
  sleep 1200
done
