"""Conflict news for the restricted Desk: headlines about war and armed conflict from trusted outlets' feeds,
plus a wider net from the GDELT news index. Agreed by Diego on 29 December 2026 (Desk only).

These are news reports, not confirmed signals. They never feed the public page or any threshold.
Writes desk/data/news.json (also in the public repo: headlines and links only).
"""
import datetime as dt, email.utils, html, json, re, urllib.parse

OUTLETS = [
    ("RNZ", "https://www.rnz.co.nz/rss/world.xml"),
    ("RNZ", "https://www.rnz.co.nz/rss/news.xml"),
    ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("ABC (Australia)", "https://www.abc.net.au/news/feed/51120/rss.xml"),
]
GDELT_Q = ('(airstrike OR airstrikes OR "missile strike" OR "drone strike" OR shelling OR invasion OR "military strike" '
           'OR "armed forces" OR ceasefire OR offensive OR insurgents) sourcelang:english')
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(
    {"query": GDELT_Q, "mode": "artlist", "format": "json", "timespan": "24h", "maxrecords": "75", "sort": "datedesc"})

RELAY = "https://signals.diegonievas.com/api/source/gdelt-conflict"

# What counts as war or armed conflict. "Strike" alone also means a labour strike, so it needs a military word with it.
CONFLICT = re.compile(r"\b(wars?|warfare|wartime|air ?strikes?|(?:military|missile|drone|precision|retaliatory|naval|rocket) (?:strikes?|attacks?)"
                      r"|missiles?|shelling|shelled|bombard\w*|bombings?|bombed|invasion|invade[ds]?|troops|soldiers|military|armed forces"
                      r"|army|navy|warships?|ceasefire|truce|hostilities|offensive|insurgen\w+|militants?|rebels?|militia\w*|artillery"
                      r"|front ?line|coup|genocide|war crimes?|hostages?|occupation forces|drones? (?:hit|attack|strike))\b", re.I)
NOT_CONFLICT = re.compile(r"\b(trade|price|culture|tariff|bidding|talent|console|star|format|streaming|cola|turf|flame) wars?\b"
                          r"|\bwar on (?:drugs|waste|crime)\b|\bsalvation army\b|\bcharm offensive\b|\boffensive (?:line|comments?|remarks?|content|tweet)"
                          r"|\bwar of words\b|\bwarhammer\b", re.I)

THEATRES = [
    ("Russia and Ukraine", r"ukrain|russia|kyiv|kremlin|zelensk|putin|donbas|donetsk|crimea|odesa|kharkiv|zaporizh"),
    ("Israel, Gaza and Lebanon", r"israel|gaza|hamas|hezbollah|lebanon|west bank|\bidf\b|netanyahu"),
    ("Iran and the Gulf", r"\biran|tehran|hormuz|persian gulf|\bgulf states"),
    ("Yemen and the Red Sea", r"yemen|houthi|red sea|bab el-mandeb|aden"),
    ("Syria and Iraq", r"syria|damascus|aleppo|\biraq|baghdad|kurd"),
    ("United States, Cuba and the Caribbean", r"\bcuba|havana|venezuela|caracas|caribbean"),
    ("Sudan", r"sudan|darfur|khartoum|\brsf\b|el fasher"),
    ("DR Congo and Great Lakes", r"congo|\bdrc\b|\bm23\b|rwanda|goma|burundi"),
    ("Sahel and West Africa", r"\bmali\b|burkina|\bniger\b|sahel|nigeria|boko haram|chad"),
    ("Horn of Africa", r"somalia|al-shabaab|ethiopia|eritrea|tigray|amhara"),
    ("Myanmar", r"myanmar|burma|junta"),
    ("Afghanistan, Pakistan and Kashmir", r"pakistan|kashmir|afghan|taliban|balochistan"),
    ("China, Taiwan and the Korean peninsula", r"taiwan|south china sea|north korea|pyongyang|\bpla\b|beijing|philippine"),
    ("The Pacific", r"papua|bougainville|solomon islands|new caledonia|fiji|vanuatu|tonga|samoa|pacific islands"),
    ("Europe and NATO", r"\bnato\b|baltic|poland|moldova|belarus|georgia\b|serbia|kosovo"),
]
STOP = set("the a an and or of to in on for at by with from as is are was were be been that this it its after over into amid says said "
           "will would could new more than about up out not but has have had who what when where how why their they his her".split())


def _text(s):
    s = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", s or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def _when(s):
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        try:
            return dt.datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            return None


def _theatre(title, summary=""):
    """The area the headline names most; the summary only breaks ties or fills in."""
    best, n = None, 0
    for name, rx in THEATRES:
        ms = list(re.finditer(rx, title, re.I))
        # On a tie, the place named later in the headline wins: "Kremlin condemns US strike on Cuba" is about Cuba.
        k = 3 * len(ms) + len(re.findall(rx, summary, re.I)) + (ms[-1].start() / 1000 if ms else 0)
        if k > n:
            best, n = name, k
    return best or "Elsewhere"


def _tokens(title):
    return {w for w in re.findall(r"[a-z0-9']+", title.lower()) if len(w) > 3 and w not in STOP}


# Words that mean conflict only next to a place where one is happening ("US struck Cuba", not "workers strike").
WEAK = re.compile(r"\b(strikes?|struck|attacks?|attacked|killed|kills|clashes|fighting|bombs?)\b", re.I)
NOT_WEAK = re.compile(r"\b(heart|shark|dog|cyber|panic|asthma) attacks?\b|\b(workers?|union|nurses|teachers|general|rail|hunger) strikes?\b|\bstruck by lightning\b|\bstruck a deal\b", re.I)


def is_conflict(title, summary=""):
    """The headline must be about conflict, or name a conflict area with a word like "strike", or the summary must say so twice."""
    hits = lambda t: 0 if (NOT_CONFLICT.search(t) and len(CONFLICT.findall(t)) <= 1) else len(CONFLICT.findall(t))
    if hits(title) >= 1 or hits(summary) >= 2:
        return True
    return bool(WEAK.search(title)) and not NOT_WEAK.search(title) and any(re.search(rx, title, re.I) for _, rx in THEATRES)


def read_outlets(get, errors):
    items = []
    for name, url in OUTLETS:
        try:
            xml = get(url, timeout=30).decode("utf-8", "replace")
        except Exception as e:
            errors[url] = f"{type(e).__name__}: {str(e)[:100]}"
            continue
        for it in re.findall(r"<item\b.*?</item>", xml, re.S):
            g = lambda tag: (re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", it, re.S) or [None, ""])[1]
            title, link, summary = _text(g("title")), _text(g("link")), _text(g("description"))[:400]
            when = _when(_text(g("pubDate")))
            if title and link.startswith("https://") and when and is_conflict(title, summary):
                items.append({"title": title, "url": link, "source": name, "kind": "outlet", "published": when, "summary": summary})
    return items


def read_gdelt(get, errors):
    import time, urllib.error
    data = None
    for attempt in range(2):  # GDELT allows one request every few seconds: wait once if it asks
        try:
            data = json.loads(get(GDELT, timeout=40).decode("utf-8", "replace") or "{}")
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:  # too busy for this server: ask once through the site's relay
                time.sleep(6)
                try:
                    data = json.loads(get(RELAY, timeout=60).decode("utf-8", "replace") or "{}")
                    break
                except Exception as e2:
                    errors["gdelt"] = f"HTTP 429 directly; through the relay: {type(e2).__name__}: {str(e2)[:80]}"
                    break
            errors["gdelt"] = f"HTTPError: {e.code}"
        except Exception as e:
            errors["gdelt"] = f"{type(e).__name__}: {str(e)[:100]}"
            break
    if data is None:
        return []
    out = []
    for a in data.get("articles", []):
        title, url, when = _text(a.get("title")), a.get("url", ""), _when(a.get("seendate", ""))
        if title and url.startswith("http") and when and is_conflict(title):
            out.append({"title": title, "url": url.replace(":443/", "/"), "source": a.get("domain", "GDELT"), "kind": "gdelt", "published": when, "summary": ""})
    return out


def collect(get, prev, now, keep_days=7):
    errors = {}
    fresh = read_outlets(get, errors) + read_gdelt(get, errors)
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    stories = []
    for s in (prev or {}).get("stories", []):  # carry earlier stories forward
        s["_tok"] = _tokens(s["title"])
        stories.append(s)
    seen = {u for s in stories for u in [s["url"]] + [a["url"] for a in s.get("also", [])]}
    # Outlets first, so an outlet headline leads a story that GDELT also found.
    for it in sorted(fresh, key=lambda x: (x["kind"] != "outlet", x["published"])):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        tok = _tokens(it["title"])
        match = next((s for s in stories if tok and s["_tok"] and len(tok & s["_tok"]) / len(tok | s["_tok"]) >= 0.45), None)
        if match:
            match.setdefault("also", []).append({"source": it["source"], "url": it["url"], "kind": it["kind"]})
            if it["kind"] == "outlet" and match["kind"] == "gdelt":  # let the outlet's headline lead
                match["also"][-1] = {"source": match["source"], "url": match["url"], "kind": "gdelt"}
                match.update(title=it["title"], url=it["url"], source=it["source"], kind="outlet")
            continue
        stories.append({"title": it["title"], "url": it["url"], "source": it["source"], "kind": it["kind"],
                        "published": iso(it["published"]), "theatre": _theatre(it["title"], it["summary"]), "also": [], "_tok": tok})
    cutoff = iso(now - dt.timedelta(days=keep_days))
    stories = [s for s in stories if s["published"] >= cutoff]
    stories.sort(key=lambda s: s["published"], reverse=True)
    for s in stories:
        s.pop("_tok", None)
    day = iso(now - dt.timedelta(hours=24))
    counts = {}
    for s in stories:
        c = counts.setdefault(s["theatre"], {"theatre": s["theatre"], "day": 0, "week": 0})
        c["week"] += 1
        c["day"] += s["published"] >= day
    return {"generated_at": iso(now), "sources": list(dict.fromkeys(n for n, _ in OUTLETS)) + ["GDELT"], "errors": errors,
            "theatres": sorted(counts.values(), key=lambda c: (-c["day"], -c["week"])), "stories": stories[:400]}
