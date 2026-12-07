#!/usr/bin/env python3
"""Daily: pull lifetime Reels metrics for every published item into insights/<ID>.json and insights/summary.csv."""
import csv, glob, json, os, sys, datetime as dt
from zoneinfo import ZoneInfo
import requests

VER = os.environ.get("GRAPH_VERSION", "v27.0"); GRAPH = f"https://graph.facebook.com/{VER}"
TOKEN = os.environ.get("FB_PAGE_TOKEN", ""); VN = ZoneInfo("Asia/Ho_Chi_Minh")
METRICS = ["blue_reels_play_count", "fb_reels_total_plays", "fb_reels_replay_count", "post_impressions_unique",
           "post_video_avg_time_watched", "post_video_view_time", "post_video_followers",
           "post_video_likes_by_reaction_type", "post_video_social_actions"]

def metric(vid, name):
    r = requests.get(f"{GRAPH}/{vid}/video_insights", params={"metric": name, "access_token": TOKEN}, timeout=60)
    j = r.json()
    if "error" in j or not j.get("data"):
        return None
    return j["data"][0]["values"][0]["value"]

def main():
    if not TOKEN: sys.exit("Missing FB_PAGE_TOKEN")
    os.makedirs("insights", exist_ok=True)
    rows = []
    for p in sorted(glob.glob("queue/*.json")):
        it = json.load(open(p, encoding="utf-8"))
        if it.get("state") != "published": continue
        if it.get("type", "reel") == "reel":
            vals = {m: metric(it["video_id"], m) for m in METRICS}
        else:
            r = requests.get(f"{GRAPH}/{it['post_id']}", params={"fields": "reactions.summary(true).limit(0),comments.summary(true).limit(0),shares", "access_token": TOKEN}, timeout=60).json()
            vals = {"reactions": r.get("reactions", {}).get("summary", {}).get("total_count"),
                    "comments": r.get("comments", {}).get("summary", {}).get("total_count"),
                    "shares": r.get("shares", {}).get("count", 0)}
        snap = {"id": it["id"], "type": it.get("type", "reel"), "topic": it.get("topic"), "domain": it.get("domain"), "published_at": it.get("published_at"),
                "fetched_at": dt.datetime.now(VN).strftime("%Y-%m-%d %H:%M"), **vals}
        json.dump(snap, open(f"insights/{it['id']}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        rows.append(snap)
    if rows:
        keys = []
        for r in rows:
            keys += [k for k in r if k not in keys]
        with open("insights/summary.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, restval=""); w.writeheader()
            for r in rows: w.writerow({k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in r.items()})
    print(f"insights updated for {len(rows)} reels")

if __name__ == "__main__":
    main()
