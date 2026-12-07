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
        vals = {m: metric(it["video_id"], m) for m in METRICS}
        snap = {"id": it["id"], "topic": it.get("topic"), "domain": it.get("domain"), "published_at": it.get("published_at"),
                "fetched_at": dt.datetime.now(VN).strftime("%Y-%m-%d %H:%M"), **vals}
        json.dump(snap, open(f"insights/{it['id']}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        rows.append(snap)
    if rows:
        keys = list(rows[0].keys())
        with open("insights/summary.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
            for r in rows: w.writerow({k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in r.items()})
    print(f"insights updated for {len(rows)} reels")

if __name__ == "__main__":
    main()
