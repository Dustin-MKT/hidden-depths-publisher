#!/usr/bin/env python3
"""One-off connection check: is the token valid, for which Page, with which permissions? Never prints the token."""
import os, sys, requests
VER = os.environ.get("GRAPH_VERSION", "v27.0"); G = f"https://graph.facebook.com/{VER}"
PAGE_ID, TOKEN = os.environ.get("FB_PAGE_ID", ""), os.environ.get("FB_PAGE_TOKEN", "")
if not (PAGE_ID and TOKEN): sys.exit("Missing FB_PAGE_ID / FB_PAGE_TOKEN secrets")
page = requests.get(f"{G}/{PAGE_ID}", params={"fields": "id,name", "access_token": TOKEN}, timeout=30).json()
print("Page:", page)
dbg = requests.get(f"{G}/debug_token", params={"input_token": TOKEN, "access_token": TOKEN}, timeout=30).json().get("data", {})
print("Token type:", dbg.get("type"), "| valid:", dbg.get("is_valid"), "| expires_at:", dbg.get("expires_at"), "(0 = never)")
print("Scopes:", dbg.get("scopes"))
need = {"pages_show_list", "pages_read_engagement", "pages_manage_posts"}
missing = need - set(dbg.get("scopes") or [])
if "error" in page or missing or not dbg.get("is_valid"):
    sys.exit(f"NOT READY. Missing scopes: {sorted(missing)} | page error: {page.get('error')}")
print("READY: Hidden Depths can be published by the workflow.")
