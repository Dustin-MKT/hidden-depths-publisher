"""Read-only diagnostics for one video/post id: prints Graph API fields (never the token).
usage: python diag.py <id>"""
import os, sys, json, requests
V = "https://graph.facebook.com/v27.0"; T = os.environ["FB_PAGE_TOKEN"]; P = os.environ["FB_PAGE_ID"]; vid = sys.argv[1]
def g(path, fields):
    r = requests.get(f"{V}/{path}", params={"fields": fields, "access_token": T}, timeout=60)
    try: j = r.json()
    except Exception: j = {"raw": r.text[:300]}
    print(f"== {path} [{fields}] HTTP {r.status_code}\n" + json.dumps(j, indent=1, ensure_ascii=False)[:3000])
g(vid, "status,published,permalink_url,created_time,updated_time,length,title,description,privacy,is_instagram_eligible,post_id,universal_video_id,content_category")
g(f"{P}/video_reels", "id,permalink_url,status,created_time,published")
g(P, "name,is_published,fan_count,followers_count,verification_status,link")
g(f"{P}/published_posts", "id,created_time,permalink_url,status_type,is_published")
