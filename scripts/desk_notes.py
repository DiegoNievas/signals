"""Uploads the Desk's private notes to Netlify Blobs (site store "desk"). Run from this Mac only.

  python3 scripts/desk_notes.py ~/Claude/signals-desk/assessment.json assessment
  python3 scripts/desk_notes.py ~/Claude/signals-desk/leads.json leads

The notes never go in this repo, which is public. Uses the Netlify CLI's saved login token.
"""
import json, os, sys, urllib.request

SITE = "cd6b2f67-b0c3-488e-a0af-e4fff2503ebc"
path, key = sys.argv[1], sys.argv[2]
assert key in ("assessment", "leads"), "key must be assessment or leads"
body = json.dumps(json.load(open(os.path.expanduser(path))), ensure_ascii=False).encode()
cfg = json.load(open(os.path.expanduser("~/Library/Preferences/netlify/config.json")))
token = list(cfg["users"].values())[0]["auth"]["token"]
req = urllib.request.Request(f"https://api.netlify.com/api/v1/blobs/{SITE}/site:desk/{key}", data=body, method="PUT",
                             headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=30) as r:
    print(key, "uploaded:", r.status)
