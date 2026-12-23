"""Checks the data before it is committed. Run from the repo root: python3 scripts/validate.py"""
import datetime as dt, json, re, sys

LEVELS = {"normal", "watch", "act", "stale"}
LAYERS = {"global", "path", "nz"}
errs = []
now = dt.datetime.now(dt.timezone.utc)
t = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))

d = json.load(open("data/indicators.json"))
ids = set()
for r in d["indicators"]:
    tag = r.get("id")
    for k in ("id", "layer", "area", "level", "what", "source_name", "source_url", "threshold", "reach", "not_meaning"):
        if not r.get(k):
            errs.append(f"{tag}: missing {k}")
    if tag in ids: errs.append(f"{tag}: duplicate id")
    ids.add(tag)
    if r.get("layer") not in LAYERS: errs.append(f"{tag}: bad layer")
    if r.get("level") not in LEVELS: errs.append(f"{tag}: bad level")
    if not str(r.get("source_url", "")).startswith("https://"): errs.append(f"{tag}: source_url must be https")
    if r.get("level") in ("normal", "watch") and not r.get("last_ok"): errs.append(f"{tag}: {r['level']} without a successful read")
    if r.get("level") == "act":
        a = r.get("act") or {}
        if not (a.get("quote") and a.get("by") and str(a.get("url", "")).startswith("https://")):
            errs.append(f"{tag}: act needs a quote, who said it and an https link")

m = json.load(open("data/manual.json"))
for k, a in (m.get("act") or {}).items():
    if k not in ids: errs.append(f"manual act: unknown indicator {k}")
    for f in ("quote", "by", "url", "set", "expires"):
        if not a.get(f): errs.append(f"manual act {k}: missing {f}")
    if a.get("expires") and t(a["expires"]) > now + dt.timedelta(days=14): errs.append(f"manual act {k}: expiry more than 14 days ahead")

h = json.load(open("data/heard.json"))
for c in h["cards"]:
    for f in ("id", "added", "expires", "heard", "source_says", "risk_nz", "would_change", "sources"):
        if not c.get(f): errs.append(f"heard {c.get('id')}: missing {f}")
    for s in c.get("sources", []):
        if not str(s.get("url", "")).startswith("https://"): errs.append(f"heard {c.get('id')}: source must be https")
    if not re.fullmatch(r"[a-z0-9-]{3,60}", str(c.get("id", ""))): errs.append(f"heard {c.get('id')}: bad id")

sys.path.insert(0, "scripts")
from stamp import ASSETS, stamp  # noqa: E402
page = open("index.html").read()
for a in ASSETS:
    if f'/{a}?v={stamp(a)}"' not in page:
        errs.append(f"index.html: the link to {a} isn't stamped with its current version; run python3 scripts/stamp.py")

if errs:
    print("\n".join(errs)); sys.exit(1)
print(f"OK: {len(ids)} indicators, {len(h['cards'])} heard cards")
