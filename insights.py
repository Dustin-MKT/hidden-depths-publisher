#!/usr/bin/env python3
"""Pull performance for every published item + Page followers.

Writes (all in insights/):
  <ID>.json          latest raw snapshot per item
  summary.csv        latest normalized metrics per item (one row per item)
  history.csv        append-only: one row per item per run (for day-over-day deltas)
  page_history.csv   append-only: Page followers per run
"""
import csv, glob, json, os, sys, datetime as dt
from zoneinfo import ZoneInfo
import requests

VER = os.environ.get("GRAPH_VERSION", "v27.0"); GRAPH = f"https://graph.facebook.com/{VER}"
TOKEN = os.environ.get("FB_PAGE_TOKEN", ""); PAGE_ID = os.environ.get("FB_PAGE_ID", "")
VN = ZoneInfo("Asia/Ho_Chi_Minh")
REEL_METRICS = ["blue_reels_play_count", "fb_reels_total_plays", "fb_reels_replay_count", "post_impressions_unique",
                "post_video_avg_time_watched", "post_video_view_time", "post_video_followers",
                "post_video_likes_by_reaction_type", "post_video_social_actions"]
COLS = ["fetched_at", "id", "type", "topic", "domain", "pillar", "published_at", "url",
        "plays", "reach", "avg_watch_s", "reactions", "comments", "shares", "new_follows"]

def get(path, **params):
    params["access_token"] = TOKEN
    try:
        j = requests.get(f"{GRAPH}/{path}", params=params, timeout=60).json()
    except Exception as e:
        return {"error": str(e)}
    return j

def reel_metric(vid, name):
    j = get(f"{vid}/video_insights", metric=name)
    if "error" in j or not j.get("data"):
        return None
    return j["data"][0]["values"][0]["value"]

def num(v):
    if isinstance(v, dict): return sum(x for x in v.values() if isinstance(x, (int, float)))
    return v

def post_counts(pid):
    r = get(pid, fields="reactions.summary(true).limit(0),comments.summary(true).limit(0),shares")
    return (r.get("reactions", {}).get("summary", {}).get("total_count"),
            r.get("comments", {}).get("summary", {}).get("total_count"),
            r.get("shares", {}).get("count", 0) if "error" not in r else None)

def main():
    if not TOKEN: sys.exit("Missing FB_PAGE_TOKEN")
    os.makedirs("insights", exist_ok=True)
    now = dt.datetime.now(VN).strftime("%Y-%m-%d %H:%M")
    rows = []
    for p in sorted(glob.glob("queue/*.json")):
        it = json.load(open(p, encoding="utf-8"))
        if it.get("state") != "published": continue
        k = it.get("type", "reel")
        row = {"fetched_at": now, "id": it["id"], "type": k, "topic": it.get("topic"), "domain": it.get("domain"),
               "pillar": it.get("pillar"), "published_at": it.get("published_at"), "url": it.get("url")}
        if k == "reel":
            raw = {m: reel_metric(it["video_id"], m) for m in REEL_METRICS}
            sa = raw.get("post_video_social_actions") or {}
            avg = raw.get("post_video_avg_time_watched")
            row.update(plays=raw.get("blue_reels_play_count") or raw.get("fb_reels_total_plays"),
                       reach=raw.get("post_impressions_unique"),
                       avg_watch_s=round(avg / 1000, 1) if isinstance(avg, (int, float)) else None,
                       reactions=num(raw.get("post_video_likes_by_reaction_type")),
                       comments=sa.get("COMMENT") if isinstance(sa, dict) else None,
                       shares=sa.get("SHARE") if isinstance(sa, dict) else None,
                       new_follows=raw.get("post_video_followers"))
            if row["reactions"] is None or row["comments"] is None:   # fall back to the post object counts
                rc, cc, sc = post_counts(it["video_id"])
                row["reactions"] = row["reactions"] if row["reactions"] is not None else rc
                row["comments"] = row["comments"] if row["comments"] is not None else cc
                row["shares"] = row["shares"] if row["shares"] is not None else sc
        else:
            raw = {}
            rc, cc, sc = post_counts(it["post_id"])
            row.update(reactions=rc, comments=cc, shares=sc)
        json.dump({**row, "raw": raw}, open(f"insights/{it['id']}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        rows.append(row)

    def write(path, cols, data, append):
        new = not os.path.exists(path) or not append
        with open(path, "a" if append else "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, restval="", extrasaction="ignore")
            if new: w.writeheader()
            for r in data: w.writerow(r)
    write("insights/summary.csv", COLS, rows, append=False)
    write("insights/history.csv", COLS, rows, append=True)

    if PAGE_ID:
        pg = get(PAGE_ID, fields="followers_count,fan_count,name")
        write("insights/page_history.csv", ["fetched_at", "followers", "likes"],
              [{"fetched_at": now, "followers": pg.get("followers_count"), "likes": pg.get("fan_count")}], append=True)
        print("page followers:", pg.get("followers_count"))
    print(f"insights updated for {len(rows)} published items")

if __name__ == "__main__":
    main()
