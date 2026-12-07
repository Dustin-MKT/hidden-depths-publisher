#!/usr/bin/env python3
"""Hidden Depths auto-publisher (runs in GitHub Actions).

Queue:  queue/<ID>.json   (written by the Hidden Depths agent)
        "type": "reel" (default) | "photo" | "text"
Media:  GitHub Release tagged <ID>:
        reel  -> <ID>_*.mp4 (reel), <ID>_story.mp4 (optional story teaser)
        photo -> <ID>_post.jpg (or any <ID>_*.jpg / .png)
        text  -> no release needed

Each run:
  1. queued items  -> upload to Meta and SCHEDULE for item["publish_at_vn"] (Vietnam time)
  2. scheduled items whose time has passed -> confirm live, post first comment, post story (reels)
Every Graph API action is recorded back into the queue file, so a re-run never double-posts.

Env: FB_PAGE_ID, FB_PAGE_TOKEN (GitHub secrets); optional GRAPH_VERSION, MAX_REELS_PER_DAY,
     MAX_POSTS_PER_DAY, AI_DISCLOSURE, DRY_RUN
"""
import glob, json, os, subprocess, sys, time, datetime as dt
from zoneinfo import ZoneInfo
import requests

VN = ZoneInfo("Asia/Ho_Chi_Minh")
VER = os.environ.get("GRAPH_VERSION", "v27.0")
GRAPH = f"https://graph.facebook.com/{VER}"
PAGE_ID = os.environ.get("FB_PAGE_ID", "")
TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
CAP = {"reel": int(os.environ.get("MAX_REELS_PER_DAY") or os.environ.get("MAX_PER_DAY") or "5"),
       "photo": int(os.environ.get("MAX_POSTS_PER_DAY") or "3"),
       "text": int(os.environ.get("MAX_POSTS_PER_DAY") or "3")}
AI_DISCLOSURE = os.environ.get("AI_DISCLOSURE", "true").lower() == "true"
DRY = os.environ.get("DRY_RUN", "0") == "1"
WORK = "work"
problems = []

def log(*a): print(dt.datetime.now(VN).strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)

def api(method, url, **kw):
    if DRY:
        log("DRY", method, url.replace(TOKEN, "***") if TOKEN else url,
            {k: v for k, v in (kw.get("data") or {}).items() if k != "access_token"})
        if url.endswith("/video_reels") or url.endswith("/video_stories"):
            return {"video_id": "DRY123", "upload_url": "https://rupload.facebook.com/video-upload/x", "success": True}
        if url.endswith("/photos"):
            return {"id": "DRYPHOTO", "post_id": "PAGE_DRYPOST"}
        if url.endswith("/feed"):
            return {"id": "PAGE_DRYTEXT"}
        p = kw.get("params") or {}
        if p.get("fields") == "status":
            return {"status": {"video_status": "ready", "publishing_phase": {"status": "complete", "publish_status": "published"}}}
        if "is_published" in (p.get("fields") or ""):
            return {"is_published": True, "permalink_url": "https://facebook.com/dry"}
        return {"success": True, "id": "DRYCOMMENT"}
    r = requests.request(method, url, timeout=600, **kw)
    try:
        j = r.json()
    except ValueError:
        j = {"raw": r.text[:500]}
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(f"{method} {url.split('?')[0]} -> {r.status_code} {json.dumps(j)[:600]}")
    return j

def save(path, item):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False, indent=2)

def fetch_assets(tag):
    """Media lives on the orphan branch `media` under media/<ID>/ (preferred) or in a GitHub Release <ID>."""
    os.makedirs(WORK, exist_ok=True)
    if not DRY:
        got = False
        if subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", "media"], capture_output=True).returncode == 0:
            names = subprocess.run(["git", "ls-tree", "--name-only", "FETCH_HEAD", f"media/{tag}/"],
                                   capture_output=True, text=True).stdout.split()
            for n in names:
                data = subprocess.run(["git", "show", f"FETCH_HEAD:{n}"], capture_output=True, check=True).stdout
                open(os.path.join(WORK, os.path.basename(n)), "wb").write(data); got = True
        if not got:
            subprocess.run(["gh", "release", "download", tag, "-D", WORK, "--clobber"], check=True)
    return glob.glob(f"{WORK}/{tag}_*")

def upload_video(edge, path, finish_params):
    """start -> binary upload to rupload -> finish. Returns video_id."""
    start = api("POST", f"{GRAPH}/{PAGE_ID}/{edge}", data={"upload_phase": "start", "access_token": TOKEN})
    vid, up = start["video_id"], start["upload_url"]
    size = os.path.getsize(path) if os.path.exists(path) else 0
    if not DRY:
        with open(path, "rb") as f:
            api("POST", up, headers={"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(size),
                                    "Content-Type": "application/octet-stream"}, data=f)
    api("POST", f"{GRAPH}/{PAGE_ID}/{edge}", data={"upload_phase": "finish", "video_id": vid, "access_token": TOKEN, **finish_params})
    return vid

def publish_ts(item):
    t = dt.datetime.strptime(item["publish_at_vn"], "%Y-%m-%d %H:%M").replace(tzinfo=VN)
    return int(t.timestamp())

def kind(item): return item.get("type", "reel")

def count_near(items, ts, k):
    return sum(1 for i in items if kind(i) == k and i.get("state") in ("scheduled", "published") and abs(publish_ts(i) - ts) < 86400)

def schedule(it, ts):
    """Upload + schedule one queued item. Returns (object_id, post_id)."""
    iid, k = it["id"], kind(it)
    if k == "text":
        r = api("POST", f"{GRAPH}/{PAGE_ID}/feed", data={"message": it["caption"], "published": "false",
                                                           "scheduled_publish_time": str(ts), "access_token": TOKEN})
        return r["id"], r["id"]
    assets = fetch_assets(iid)
    if k == "photo":
        img = next((a for a in assets if a.lower().endswith((".jpg", ".jpeg", ".png"))), None)
        if not img: raise RuntimeError("photo asset (.jpg/.png) not found in release")
        if DRY:
            r = api("POST", f"{GRAPH}/{PAGE_ID}/photos", data={"caption": it["caption"], "published": "false", "scheduled_publish_time": str(ts)})
        else:
            with open(img, "rb") as f:
                r = api("POST", f"{GRAPH}/{PAGE_ID}/photos", files={"source": f},
                        data={"caption": it["caption"], "published": "false", "scheduled_publish_time": str(ts), "access_token": TOKEN})
        return r.get("id"), r.get("post_id") or r.get("id")
    reel = next((a for a in assets if a.endswith(".mp4") and not a.endswith("_story.mp4")), None)
    if not reel: raise RuntimeError("reel mp4 asset not found in release")
    vid = upload_video("video_reels", reel, {
        "video_state": "SCHEDULED", "scheduled_publish_time": str(ts),
        "description": it["caption"], "title": it.get("title", ""),
        "is_ai_generated": "true" if AI_DISCLOSURE else "false"})
    return vid, None

def is_live(it):
    if kind(it) == "reel":
        s = api("GET", f"{GRAPH}/{it['video_id']}", params={"fields": "status", "access_token": TOKEN}).get("status", {})
        it["last_status"] = s
        pp = s.get("publishing_phase", {})
        return pp.get("publish_status") == "published" or pp.get("status") == "complete", f"https://www.facebook.com/reel/{it['video_id']}/"
    r = api("GET", f"{GRAPH}/{it['post_id']}", params={"fields": "is_published,permalink_url", "access_token": TOKEN})
    return bool(r.get("is_published")), r.get("permalink_url")

def main():
    if not (PAGE_ID and TOKEN) and not DRY:
        sys.exit("Missing FB_PAGE_ID / FB_PAGE_TOKEN secrets")
    now = int(time.time())
    files = sorted(glob.glob("queue/*.json"))
    items = {p: json.load(open(p, encoding="utf-8")) for p in files}

    for path, it in items.items():
        iid, k = it["id"], kind(it)
        try:
            st = it.setdefault("state", "queued")
            if st == "queued":
                ts = publish_ts(it)
                if ts < now + 15 * 60:   # too close / in the past: next valid slot (+20 min)
                    ts = now + 20 * 60
                    it["publish_at_vn"] = dt.datetime.fromtimestamp(ts, VN).strftime("%Y-%m-%d %H:%M")
                    it.setdefault("log", []).append("publish time moved forward (was too soon)")
                if ts > now + 28 * 86400:
                    log(iid, "more than 28 days ahead; waiting"); continue
                if count_near(items.values(), ts, k) >= CAP[k]:
                    log(iid, f"{k} cap {CAP[k]}/24h reached around that time; waiting"); continue
                it["state"] = "uploading"; save(path, it)       # guard against double upload if the run dies here
                obj, post = schedule(it, ts)
                it.update(state="scheduled", scheduled_ts=ts)
                if k == "reel": it["video_id"] = obj
                else: it["object_id"], it["post_id"] = obj, post
                it.setdefault("log", []).append(f"scheduled {k} {obj} for {it['publish_at_vn']} VN")
                log(iid, "scheduled", k, obj, it["publish_at_vn"])
                save(path, it)

            elif st == "uploading":
                problems.append(f"{iid}: previous run stopped mid-upload. Check Meta Business Suite for a duplicate, then set state back to 'queued' or to 'scheduled' with its id.")

            elif st == "scheduled" and now >= it["scheduled_ts"] + 5 * 60:
                live, url = is_live(it)
                if live:
                    it["state"] = "published"; it["published_at"] = dt.datetime.now(VN).strftime("%Y-%m-%d %H:%M")
                    it["url"] = url; log(iid, "published", url)
                elif now > it["scheduled_ts"] + 6 * 3600:
                    problems.append(f"{iid}: not live 6h after schedule")
                save(path, it)

            if it.get("state") == "published":
                target = it.get("video_id") if k == "reel" else it.get("post_id")
                if it.get("first_comment") and not it.get("comment_id") and not it.get("comment_error"):
                    try:
                        c = api("POST", f"{GRAPH}/{target}/comments", data={"message": it["first_comment"], "access_token": TOKEN})
                        it["comment_id"] = c.get("id", "ok"); log(iid, "first comment posted")
                    except Exception as e:
                        it["comment_error"] = str(e)[:300]; problems.append(f"{iid}: comment failed: {e}")
                if k == "reel" and it.get("story", True) and not it.get("story_id") and not it.get("story_error"):
                    story = next((a for a in fetch_assets(iid) if a.endswith("_story.mp4")), None)
                    if story:
                        try:
                            it["story_id"] = upload_video("video_stories", story, {}); log(iid, "story posted")
                        except Exception as e:
                            it["story_error"] = str(e)[:300]; problems.append(f"{iid}: story failed: {e}")
                    else:
                        it["story_error"] = "no story asset"
                save(path, it)
        except Exception as e:
            if it.get("state") == "uploading": it["state"] = "error"
            it.setdefault("log", []).append(f"ERROR {e}"[:400]); save(path, it)
            problems.append(f"{iid}: {e}")

    if problems:
        print("\n".join(["PROBLEMS:"] + problems)); sys.exit(1)

if __name__ == "__main__":
    main()
