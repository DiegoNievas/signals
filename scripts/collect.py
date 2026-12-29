"""Collects the Wave 1 indicators into data/indicators.json.

Run from the repo root: python3 scripts/collect.py
Each reader returns (level, what, as_of, details). A reader that fails keeps the previous value;
the indicator turns "stale" once its last good read is older than its max_age_h.
Levels come only from the written thresholds in scripts/indicators.py (also in UPDATING.md).
"Act" is never set here: only data/manual.json can do that, by quoting an official instruction.
"""
from zoneinfo import ZoneInfo
import csv, datetime as dt, html, io, json, os, re, statistics, sys, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from indicators import INDICATORS, LAYERS  # noqa: E402

UA = "signals.diegonievas.com collector (+https://signals.diegonievas.com)"
NOW = dt.datetime.now(dt.timezone.utc)
NZ_TZ = ZoneInfo("Pacific/Auckland")
ISO = lambda d: d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url, timeout=40, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url, **kw):
    return json.loads(get(url, **kw))


RELAY = "https://signals.diegonievas.com/api/source/"


def get_source(url, key, timeout=40):
    """Read a public page directly; if its bot protection refuses GitHub's servers (HTTP 403), read the same page
    through this site's own Netlify function, which fetches only that fixed address and returns it unchanged."""
    try:
        return get(url, timeout=timeout), "direct"
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise
    try:
        return get(RELAY + key, timeout=timeout + 20), "relay"
    except urllib.error.HTTPError as e:
        why = "a bot-protection challenge" if e.code == 502 else f"HTTP {e.code}"
        raise RuntimeError(f"the site's bot protection refuses automated reads, directly (HTTP 403) and through the relay ({why})") from e


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def links(page, base, prefix):
    out, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>([\s\S]*?)</a>', page, re.I):
        url = urllib.parse.urljoin(base, html.unescape(m.group(1)))
        title = strip(m.group(2))
        if not (url.startswith(prefix) if prefix.startswith("http") else urllib.parse.urlparse(url).path.startswith(prefix)):
            continue
        if len(title) < 8 or url in seen:
            continue
        seen.add(url)
        out.append({"title": title[:200], "url": url})
    return out


# ---------------------------------------------------------------- glance
# Each reader also returns a "glance" for the tiles: one big figure, a few words and, where it helps,
# a small chart. Every figure in it comes from the same source read as the level; nothing is estimated.

def glance(big, label, viz=None):
    return {"big": big, "label": label, "viz": viz}


def bars(items, bad):
    """items: [{"label", "value", "mark", "max"}]; bad = "above" or "below" the mark."""
    return {"type": "bars", "bad": bad, "items": items}


def spark(series, mark=None, mark_label=None):
    return {"type": "spark", "points": [round(v, 1) for _, v in series], "from": series[0][0], "to": series[-1][0],
            "mark": round(mark, 1) if mark is not None else None, "mark_label": mark_label}


# ---------------------------------------------------------------- global

def global_grids(prev, manual):
    m = manual.get("global-grids")
    if not m:
        raise RuntimeError("no manual entry in data/manual.json")
    level = "watch" if m.get("high_risk_areas") else "normal"
    n = len(m.get("high_risk_areas") or [])
    return level, m["what"], m["as_of"], {"source_url": m["source_url"], "source_name": m["source_name"], "checked": m["checked"],
                                          "glance": glance(str(n), "North American areas at high risk this winter")}


def food(prev, manual):
    page = get("https://www.fao.org/worldfoodsituation/foodpricesindex/en/").decode("utf-8", "replace")
    m = re.search(r'href="([^"]*food_price_indices_data[^"]*\.csv[^"]*)"', page)
    if not m:
        raise RuntimeError("CSV link not found on FAO page")
    raw = get(urllib.parse.urljoin("https://www.fao.org/", html.unescape(m.group(1)))).decode("utf-8-sig", "replace")
    rows = []
    for r in csv.reader(io.StringIO(raw)):
        if len(r) > 1 and re.match(r"^\d{4}-\d{2}", r[0].strip()):
            try:
                rows.append((r[0].strip()[:7], float(r[1])))
            except ValueError:
                pass
    rows.sort()
    if len(rows) < 13:
        raise RuntimeError("too few rows in FAO CSV")
    month, val = rows[-1]
    prev_m = rows[-2][1]
    yago = dict(rows).get(f"{int(month[:4]) - 1}{month[4:]}")
    yoy = (val / yago - 1) * 100 if yago else None
    mom = (val / prev_m - 1) * 100
    level = "watch" if (yoy is not None and yoy >= 10) or mom >= 5 else "normal"
    what = f"The index was {val:.1f} points in {month_name(month)}, {pct(mom)} on the month" + (f" and {pct(yoy)} on a year earlier." if yoy is not None else ".")
    g = glance(f"{'+' if yoy >= 0 else '−'}{abs(yoy):.1f}%" if yoy is not None else f"{val:.0f}",
               "on a year earlier (watch at +10%)" if yoy is not None else f"index points, {month_name(month)}", spark(rows[-24:]))
    return level, what, month, {"value": val, "mom_pct": round(mom, 1), "yoy_pct": round(yoy, 1) if yoy is not None else None, "glance": g}


def geopolitics(prev, manual):
    import xlrd  # installed by the workflow
    book = xlrd.open_workbook(file_contents=get("https://www.matteoiacoviello.com/gpr_files/data_gpr_export.xls", timeout=60))
    sh = book.sheet_by_index(0)
    head = [str(c.value).strip().lower() for c in sh.row(0)]
    im, ig = head.index("month"), head.index("gpr")
    series = []
    for i in range(1, sh.nrows):
        g, mo = sh.cell_value(i, ig), sh.cell_value(i, im)
        if g in ("", None):
            continue
        if isinstance(mo, float):
            y, mth, *_ = xlrd.xldate_as_tuple(mo, book.datemode)
            mo = f"{y:04d}-{mth:02d}"
        series.append((str(mo)[:7], float(g)))
    series.sort()
    month, val = series[-1]
    window = [v for _, v in series[-121:-1]]
    p90 = statistics.quantiles(window, n=10)[-1]
    level = "watch" if val > p90 else "normal"
    what = f"The index was {val:.0f} in {month_name(month)}; the 90th percentile of the previous ten years is {p90:.0f}."
    g = glance(f"{val:.0f}", f"index for {month_name(month)} (watch above {p90:.0f})", spark(series[-24:], p90, "watch line"))
    return level, what, month, {"value": round(val, 1), "p90_10y": round(p90, 1), "glance": g}


def space_weather(prev, manual):
    j = get_json("https://services.swpc.noaa.gov/products/noaa-scales.json")
    cur = j.get("0") or {}
    sc = lambda d, k: int((d.get(k) or {}).get("Scale") or 0)
    g, s, r = sc(cur, "G"), sc(cur, "S"), sc(cur, "R")
    fc = max([sc(j.get(str(d)) or {}, "G") for d in (1, 2, 3)] or [0])
    level = "watch" if max(g, s, r) >= 3 or fc >= 4 else "normal"
    what = f"Now: geomagnetic G{g}, solar radiation S{s}, radio blackout R{r}. Highest geomagnetic level forecast for the next three days: G{fc}."
    date = (cur.get("DateStamp") or "") + ("T" + cur["TimeStamp"] + "Z" if cur.get("TimeStamp") else "")
    gl = glance(f"G{g}", f"geomagnetic now; G{fc} forecast", bars([
        {"label": "Geomagnetic", "value": g, "mark": 3, "max": 5, "text": f"G{g}"},
        {"label": "Solar radiation", "value": s, "mark": 3, "max": 5, "text": f"S{s}"},
        {"label": "Radio blackout", "value": r, "mark": 3, "max": 5, "text": f"R{r}"}], "above"))
    return level, what, date or ISO(NOW), {"G": g, "S": s, "R": r, "G_forecast_max": fc, "glance": gl}


ST = "https://www.safetravel.govt.nz"
ST_LEVELS = [("avoid", "Do not travel"), ("high", "Avoid non-essential travel"), ("medium", "Exercise increased caution"),
             ("low", "Exercise normal precautions"), ("normal", "No advice level")]


def st_reason(page, name):
    """MFAT's own words for why a destination is at Do not travel: from "Do not travel to ..." up to the sentence
    that gives the level (at most three sentences), or just the first sentence. Quoted, never rewritten."""
    t = html.unescape(html.unescape(page))
    t = re.sub(r"\\u003C.*?\\u003E", " ", t)  # the advice is JSON inside an attribute, its own tags escaped
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), t)
    t = html.unescape(t).replace("\xa0", " ")
    cands = []
    for m in re.finditer(r"Do not travel\s+to\s", t, re.I):
        chunk = re.sub(r"\s+", " ", t[m.start():m.start() + 900].split('"')[0]).strip()
        sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", chunk)
        keep = next((sents[:i + 1] for i, x in enumerate(sents[:3]) if re.search(r"level 4 of 4", x, re.I)), sents[:1])
        q = " ".join(keep).strip()
        if len(q) > 20 and q not in cands:
            cands.append(q)
    first = name.split(" (")[0].split()[0].lower()
    return next((c for c in cands if re.match(rf"do not travel\s+to\s+(the\s+)?{re.escape(first)}", c, re.I)), cands[0] if cands else None)


def travel(prev, manual):
    """MFAT SafeTravel: the overall advice level for every destination, embedded as JSON in the destinations page."""
    page = get(ST + "/destinations").decode("utf-8", "replace")
    m = re.search(r'data-[a-z-]+="([^"]*adviceLevels[^"]*)"', page)
    if not m:
        raise RuntimeError("destination data not found on the SafeTravel page")
    data = json.loads(html.unescape(m.group(1))).get("data") or []
    dests = {x["link"]["title"]: {"level": x.get("adviceLevel"), "url": urllib.parse.urljoin(ST, x["link"]["href"]), "updated": x.get("updatedDate")}
             for x in data if x.get("link")}
    if len(dests) < 100:
        raise RuntimeError(f"only {len(dests)} destinations found on the SafeTravel page")
    pd = (prev or {}).get("details") or {}
    before = pd.get("levels") or {}
    # A destination "raised" to Do not travel = at that level now, not at it on our last good read.
    # On the very first read there is nothing to compare with, so nothing counts as raised.
    raised = [r for r in pd.get("raised", []) if r["seen"] >= ISO(NOW - dt.timedelta(days=30))]
    if before:
        for name, d in dests.items():
            if d["level"] == "avoid" and before.get(name) != "avoid":
                raised.append({"name": name, "from": dict(ST_LEVELS).get(before.get(name), "not listed"), "seen": ISO(NOW), "url": d["url"]})
    recent = [r for r in raised if r["seen"] >= ISO(NOW - dt.timedelta(days=7))]
    # MFAT's own reason for each "Do not travel" destination, quoted from its page. Re-read only when the advice is updated.
    old_reasons = {r["name"]: r for r in pd.get("do_not_travel", [])}
    dnt = []
    for name, d in sorted(dests.items()):
        if d["level"] != "avoid":
            continue
        o = old_reasons.get(name)
        if o and o.get("updated") == d["updated"] and o.get("reason"):
            reason = o["reason"]
        else:
            reason = None
            try:
                reason = st_reason(get(d["url"]).decode("utf-8", "replace"), name)
            except Exception:
                pass
        dnt.append({"name": name, "url": d["url"], "updated": d["updated"], "reason": reason})
    counts = {k: sum(1 for d in dests.values() if d["level"] == k) for k, _ in ST_LEVELS}
    level = "watch" if recent else "normal"
    n = counts["avoid"]
    what = f"MFAT advises New Zealanders not to travel to {n} destinations" + (
        "; newly raised to Do not travel: " + ", ".join(r["name"] for r in recent) + "." if recent else
        ("; none raised to Do not travel in the last 7 days." if before else "; the next readings will show any destination raised to Do not travel."))
    upd = max((dt.datetime.strptime(d["updated"], "%d %B %Y") for d in dests.values() if d.get("updated")), default=None)
    g = glance(str(n), "destinations at \u2018Do not travel\u2019" + ("; new: " + ", ".join(r["name"] for r in recent) if recent else ""),
               bars([{"label": lbl, "value": counts[k], "mark": None, "max": max(counts.values()), "text": str(counts[k])}
                     for k, lbl in [("avoid", "Do not travel"), ("high", "Avoid non-essential"), ("medium", "Increased caution"), ("low", "Normal precautions")]], "none"))
    g["list"] = [{"title": d["name"], "text": d["reason"], "url": d["url"]} for d in dnt]
    g["list_title"] = "Do not travel, in MFAT\u2019s words"
    return level, what, upd.strftime("%Y-%m-%d") if upd else ISO(NOW), {
        "counts": counts, "levels": {k: v["level"] for k, v in dests.items()}, "raised": raised, "do_not_travel": dnt, "glance": g}


# ---------------------------------------------------------------- WHO outbreaks

WHO_API = "https://www.who.int/api/news/diseaseoutbreaknews?sf_culture=en&$orderby=PublicationDateAndTime%20desc&$top=40&$select=Title,PublicationDateAndTime,UrlName"
WHO_ITEM = "https://www.who.int/emergencies/disease-outbreak-news/item/"
RISK_LV = r"(very high|high|moderate|low)"
GLOBAL_RISK = [
    re.compile(rf"global(?:\s+public\s+health)?\s+risk[^.;]{{0,90}}?\b(?:as|is|be|remains|was)\s+{RISK_LV}\b", re.I),
    re.compile(rf"\brisk\b[^.;]{{0,60}}?\bat\s+the\s+global\s+level\s+(?:is|was|as|remains)\s+(?:assessed\s+as\s+)?{RISK_LV}\b", re.I),
    re.compile(rf"\b{RISK_LV}\s+at\s+the\s+global\s+level\b", re.I),
    re.compile(rf"\brisk\b[^.;]{{0,60}}?\bat\s+(?:the\s+)?regional\s+and\s+global\s+levels?\s+(?:is|was)\s+assessed\s+as\s+{RISK_LV}\b", re.I),
]
ANY_RISK = re.compile(rf"\brisk\b[^.;]{{0,160}}?\b(?:as|is|remains|be)\s+{RISK_LV}\b", re.I)


def who_risk(page):
    """WHO's own sentence on the global risk, from the report's risk assessment section. Returns (level or None, quote)."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    i = t.find("WHO risk assessment")
    if i < 0:
        return None, None
    sents = re.split(r"(?<=[.])\s+(?=[A-Z])", t[i + len("WHO risk assessment"):i + 6000])
    for s in sents:
        for p in GLOBAL_RISK:
            m = p.search(s)
            if m:
                return m.group(1).lower(), s.strip()
    first = next((s.strip() for s in sents[:8] if ANY_RISK.search(s)), None)  # shown for context; never sets a level
    return None, first


def outbreaks(prev, manual):
    j = get_json(WHO_API)
    cut = ISO(NOW - dt.timedelta(days=30))
    items = [v for v in j.get("value", []) if (v.get("PublicationDateAndTime") or "") >= cut]
    old = {r["id"]: r for r in (((prev or {}).get("details") or {}).get("reports") or [])}
    reports = []
    for v in items:
        rid = v["UrlName"]
        r = old.get(rid)
        if not r:
            lvl, quote = who_risk(get(WHO_ITEM + rid).decode("utf-8", "replace"))
            r = {"id": rid, "title": v["Title"].strip(), "date": v["PublicationDateAndTime"][:10], "url": WHO_ITEM + rid,
                 "global_risk": lvl, "quote": quote[:420] + ("…" if quote and len(quote) > 420 else "") if quote else None}
        reports.append(r)
    order = ["low", "moderate", "high", "very high"]
    stated = [r["global_risk"] for r in reports if r["global_risk"]]
    top = max(stated, key=order.index) if stated else None
    flagged = [r for r in reports if r["global_risk"] in ("high", "very high")]
    level = "watch" if flagged else "normal"
    n = len(reports)
    what = (f"WHO published {n} Disease Outbreak News report{'s' if n != 1 else ''} in the last 30 days. " +
            ("Global risk assessed as " + flagged[0]["global_risk"] + ": " + flagged[0]["title"] + "." if flagged else
             (f"The highest global risk WHO stated in them is {top}." if top else "None of them states a global risk level.")))
    counts = {lv: sum(1 for r in reports if r["global_risk"] == lv) for lv in order}
    counts["not stated"] = sum(1 for r in reports if not r["global_risk"])
    g = glance(top.capitalize() if top else "–", "highest global risk WHO stated in the last 30 days (watch at high)",
               bars([{"label": lbl.capitalize(), "value": counts[lbl], "mark": None, "max": max(1, max(counts.values())), "text": str(counts[lbl])}
                     for lbl in ["very high", "high", "moderate", "low", "not stated"]], "none"))
    g["list"] = [{"title": f"{r['title']} ({r['date']})", "text": r["quote"], "url": r["url"]} for r in reports]
    g["list_title"] = "Reports, with WHO\u2019s own risk wording"
    return level, what, items[0]["PublicationDateAndTime"][:10] if items else ISO(NOW), {"reports": reports, "glance": g}


# ---------------------------------------------------------------- paths into NZ

CHOKES = [("Suez", "Suez Canal"), ("Mandeb", "Bab el-Mandeb"), ("Hormuz", "Strait of Hormuz"), ("Malacca", "Malacca Strait"), ("Taiwan", "Taiwan Strait")]
ARC = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"


def day(v):
    """PortWatch dates: a DateOnly string ("2026-12-20") today, epoch milliseconds in older layers."""
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
    return str(v)[:10]


BASE_FROM, BASE_TO = "2023-01-01", "2023-10-31"  # fixed baseline; see UPDATING.md


def chokepoint_rows(pid, where_dates):
    where = urllib.parse.quote(f"portid = '{pid}' AND {where_dates}")
    rows, off = [], 0
    while True:
        j = get_json(f"{ARC}/Daily_Chokepoints_Data/FeatureServer/0/query?where={where}&outFields=date,n_total&orderByFields=date&resultOffset={off}&resultRecordCount=1000&f=json", timeout=60)
        if "error" in j:  # ArcGIS reports refusals (such as its quota) inside an HTTP 200 reply
            raise RuntimeError(f"PortWatch: {j['error'].get('message', 'error')}")
        feats = j.get("features", [])
        rows += [(day(f["attributes"]["date"]), f["attributes"]["n_total"] or 0) for f in feats]
        if len(feats) < 1000:
            return sorted(rows)
        off += 1000


# The same PortWatch table as a ready-made download. Used when the live service turns requests away:
# its quota is shared by every PortWatch user and has run out for days at a time.
PORTWATCH_CSV = "https://hub.arcgis.com/api/download/v1/items/3da2b9ca97684916b75c4013f95d18ab/csv?redirect=true&layers=0"


def chokepoint_series():
    """{label: [(date, ships), ...]} from 2023 on, for each chokepoint in CHOKES, and where it came from."""
    since = (NOW - dt.timedelta(days=30)).strftime("%Y-%m-%d")
    try:
        ids = get_json(f"{ARC}/PortWatch_chokepoints_database/FeatureServer/0/query?where=1%3D1&outFields=portid,portname&returnGeometry=false&f=json")
        if "error" in ids:
            raise RuntimeError(f"PortWatch: {ids['error'].get('message', 'error')}")
        names = {f["attributes"]["portid"]: f["attributes"]["portname"] for f in ids.get("features", [])}
        out = {}
        for key, label in CHOKES:
            pid = next((p for p, n in names.items() if key.lower() in (n or "").lower()), None)
            if pid:
                out[label] = chokepoint_rows(pid, f"date >= DATE '{BASE_FROM}' AND date <= DATE '{BASE_TO}'") + chokepoint_rows(pid, f"date >= DATE '{since}'")
        return out, "live"
    except Exception as e:
        live_err = f"{type(e).__name__}: {str(e)[:80]}"
    import csv, io
    text = get(PORTWATCH_CSV, timeout=180).decode("utf-8-sig", "replace")
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        d = r["date"].replace("/", "-")[:10]
        if d < BASE_FROM:
            continue
        label = next((lb for key, lb in CHOKES if key.lower() in r["portname"].lower()), None)
        if label:
            out.setdefault(label, []).append((d, int(float(r["n_total"] or 0))))
    return {k: sorted(v) for k, v in out.items()}, f"download file (live service: {live_err})"


def shipping(prev, manual):
    series, via = chokepoint_series()
    found, lines, low, items = [], [], [], []
    since = (NOW - dt.timedelta(days=30)).strftime("%Y-%m-%d")
    latest = None
    for key, label in CHOKES:
        rows = series.get(label)
        if not rows:
            lines.append(f"{label}: not found in PortWatch")
            continue
        base = [(d, v) for d, v in rows if BASE_FROM <= d <= BASE_TO]
        recent = [(d, v) for d, v in rows if d >= since]
        if len(base) < 250 or len(recent) < 7:
            lines.append(f"{label}: not enough data")
            continue
        last7 = [v for _, v in recent[-7:]]
        avg_base = sum(v for _, v in base) / len(base)
        ratio = (sum(last7) / 7) / avg_base if avg_base else None
        d = recent[-1][0]
        latest = max(latest or d, d)
        found.append(label)
        if ratio is not None:
            lines.append(f"{label}: {ratio * 100:.0f}% of its 2023 level")
            items.append({"label": label, "value": round(ratio * 100), "mark": 60, "max": 150, "text": f"{ratio * 100:.0f}%"})
            if ratio < 0.6:
                low.append(label)
    if not found:
        raise RuntimeError("no chokepoints read")
    level = "watch" if low else "normal"
    what = ("Traffic is well below its 2023 level at " + ", ".join(low) + ". " if low else "Traffic through the main chokepoints is within its usual range. ") + "; ".join(lines) + " (last 7 days of data against the January to October 2023 average)."
    worst = min(items, key=lambda i: i["value"]) if items else None
    g = glance(worst["text"] if worst else "–", f"{worst['label']}: ships passing vs 2023" if worst else "no data", bars(items, "below"))
    return level, what, latest, {"low": low, "baseline": f"{BASE_FROM} to {BASE_TO}", "read_via": via, "glance": g}




MSO = {"petrol": 28, "diesel": 21, "jet fuel": 24}


# MBIE publishes the figures behind its fuel stock page on data.govt.nz, which (unlike mbie.govt.nz) lets
# automated reads through. One CSV per fuel: DATE, days of supply, STOCK CATEGORY.
FUEL_DATASET = "https://catalogue.data.govt.nz/api/3/action/package_show?id=536383ca-3907-491e-89d7-ca307cb74db7"


CHALLENGE = re.compile(rb"Pardon Our Interruption|_Incapsula_Resource|cf-chl-|captcha", re.I)


def get_data(url, key, timeout=60):
    """A data file read directly, or through the site's relay when bot protection sends a challenge page instead."""
    try:
        b = get(url, timeout=timeout)
        if not CHALLENGE.search(b[:4000]):
            return b
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise
    try:
        return get(RELAY + key, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise RuntimeError("data.govt.nz's bot protection turned the read away, directly and through the relay"
                           + (" (a bot-protection challenge)" if e.code == 502 else f" (HTTP {e.code})")) from e


FUEL_FILES = [("petrol", "petrol", "fuel-petrol"), ("diesel", "diesel", "fuel-diesel"), ("jet fuel", "jet", "fuel-jet")]


def fuel_series():
    """{date: {fuel: {category: days}}} from MBIE's weekly fuel stock data."""
    import csv, io
    res = json.loads(get_data(FUEL_DATASET, "fuel-dataset"))["result"]["resources"]
    out = {}
    for f, name, key in FUEL_FILES:
        r = next((r for r in res if name in (r.get("name") or "").lower() and (r.get("format") or "").upper() == "CSV"), None)
        if not r:
            raise RuntimeError(f"no {f} file in MBIE's data.govt.nz dataset")
        for row in csv.reader(io.StringIO(get_data(r["url"], key).decode("utf-8-sig", "replace"))):
            if len(row) >= 3 and re.match(r"\d{4}-\d{2}-\d{2}$", row[0].strip()):
                out.setdefault(row[0].strip(), {}).setdefault(f, {})[row[2].strip().lower()] = float(row[1])
    return out


def fuel(prev, manual):
    series = fuel_series()
    dates = sorted(d for d, v in series.items() if len(v) == 3)
    if not dates:
        raise RuntimeError("no complete MBIE update in the data")

    def snap(d):
        v = series[d]
        cat = lambda f, c: next((x for k, x in v[f].items() if k.startswith(c)), 0.0)
        inc = [cat(f, "in-country") for f in ["petrol", "diesel", "jet fuel"]]
        eez = [cat(f, "on water within") for f in ["petrol", "diesel", "jet fuel"]]
        out_ = [cat(f, "on water outside") for f in ["petrol", "diesel", "jet fuel"]]
        return inc, eez, [inc[i] + eez[i] + out_[i] for i in range(3)]

    as_of = dates[-1]
    inc, eez, total = snap(as_of)
    below_now, parts, items = [], [], []
    for i, f in enumerate(["petrol", "diesel", "jet fuel"]):
        near = inc[i] + eez[i]
        parts.append(f"{f.capitalize()}: {near:.1f} days in or near NZ (obligation level {MSO[f]}), {total[i]:.1f} including ships further out")
        items.append({"label": f.capitalize(), "value": round(near, 1), "mark": MSO[f], "max": 60, "text": f"{near:.0f} days"})
        if near < MSO[f]:
            below_now.append(f)
    # The obligation is a monthly average per importer, so one snapshot below it isn't a breach.
    # Watch only when the same fuel is below in two consecutive MBIE updates (one entry per "as at" date).
    # The data holds every update, so the previous one is read from it rather than remembered.
    hist = []
    for d in dates[-6:]:
        i2, e2, _ = snap(d)
        hist.append({"as_of": d, "below": [f for k, f in enumerate(["petrol", "diesel", "jet fuel"]) if i2[k] + e2[k] < MSO[f]]})
    two = set(hist[-1]["below"]) & set(hist[-2]["below"]) if len(hist) >= 2 else set()
    low = [f for f in ["petrol", "diesel", "jet fuel"] if f in two]
    level = "watch" if low else "normal"
    if low:
        head = "Below the level of cover the minimum stockholding obligation requires for " + " and ".join(low) + " in two MBIE updates in a row. "
    elif below_now:
        head = "This MBIE update is below the obligation level for " + " and ".join(below_now) + "; watch needs two updates in a row. "
    else:
        head = "All fuels are at or above the level of cover the minimum stockholding obligation requires. "
    when = dt.datetime.strptime(as_of, "%Y-%m-%d").strftime("%-d %B %Y")
    what = f"MBIE figures for {when}. " + head + ". ".join(parts) + ". (The obligation itself is a monthly average for each importer.)"
    worst = min(items, key=lambda i: i["value"] - i["mark"])
    g = glance(worst["text"], f"{worst['label'].lower()} in or near NZ (obligation level {worst['mark']})", bars(items, "below"))
    return level, what, as_of, {"in_country": inc, "within_eez": eez, "total": total, "below_now": below_now, "low": low,
                                "updates": hist, "glance": g}




def internet(prev, manual):
    until = int(NOW.timestamp())
    notes, hits = [], 0
    j = get_json(f"https://api.ioda.inetintel.cc.gatech.edu/v2/outages/events?entityType=country&entityCode=NZ&from={until - 86400}&until={until}&format=codf", timeout=60)
    if j.get("error"):
        raise RuntimeError(f"IODA error: {j['error']}")
    since = until - 86400
    # Country-level events lasting at least an hour that overlap the last 24 hours; shorter blips don't count.
    ev = [e for e in (j.get("data") or []) if (e.get("duration") or 0) >= 3600
          and e.get("start", 0) + (e.get("duration") or 0) >= since and e.get("start", 0) <= until]
    hits += len(ev)
    notes.append(f"IODA: {len(ev)} country-level outage event{'s' if len(ev) != 1 else ''} of an hour or more in the last 24 hours")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN")
    if tok:
        try:
            r = get_json("https://api.cloudflare.com/client/v4/radar/annotations/outages?location=NZ&dateRange=2d&format=json", headers={"Authorization": "Bearer " + tok})
            a = (r.get("result") or {}).get("annotations") or []
            hits += len(a)
            notes.append(f"Cloudflare Radar: {len(a)} verified outage{'s' if len(a) != 1 else ''} in the last 48 hours")
        except Exception as e:  # Radar is a second opinion; IODA alone still counts
            notes.append(f"Cloudflare Radar unavailable ({str(e)[:60]})")
    level = "watch" if hits else "normal"
    events = [{"start": ISO(dt.datetime.fromtimestamp(e["start"], dt.timezone.utc)), "duration_min": round((e.get("duration") or 0) / 60),
               "datasource": e.get("datasource"), "method": e.get("method")} for e in ev]
    return level, "; ".join(notes) + ".", ISO(NOW), {"events": hits, "ioda": events,
                                                    "glance": glance(str(hits), "national outages of an hour or more, last 24 hours")}


def cyber(prev, manual):
    inc = get_json("https://cyber.diegonievas.com/data/incidents.json")
    cut = (NOW - dt.timedelta(days=7)).date().isoformat()
    nz = [r for r in inc if r.get("country") == "New Zealand" and r.get("date", "") >= cut]
    nz_list = [{"target": r["target"], "date": r["date"], "url": r["source_url"]} for r in nz]
    tracker = f"{len(nz)} confirmed incident{'s' if len(nz) != 1 else ''} in New Zealand in the last 7 days on the tracker"
    try:
        page = get_source("https://www.ncsc.govt.nz/alerts/", "ncsc-alerts")[0].decode("utf-8", "replace")
        alerts = links(page, "https://www.ncsc.govt.nz/alerts/", "/alerts/")
        alerts = [a for a in alerts if urllib.parse.urlparse(a["url"]).path.rstrip("/") != "/alerts"][:10]
        for a in alerts:  # card titles start with their category, e.g. "Vulnerability alerts CVE-…"
            a["title"] = re.sub(r"^(?:[A-Z][a-z]+ )?alerts?\s+", "", a["title"])
        if not alerts:
            raise RuntimeError("no alerts found on the NCSC NZ page")
    except Exception as e:
        # Either half of the threshold is enough for watch, so the tracker alone can show watch.
        # Normal needs both halves read: without NCSC NZ the error stands and the row goes stale in time.
        if len(nz) >= 2:
            return "watch", tracker + "; NCSC NZ alerts could not be read this time.", ISO(NOW), {"nz_incidents": nz_list, "ncsc": [], "ncsc_error": str(e)[:120],
                    "glance": glance(str(len(nz)), "confirmed NZ incidents in 7 days (watch at 2)")}
        raise RuntimeError(f"NCSC NZ alerts unreadable ({str(e)[:80]}); the tracker alone can't show normal")
    seen = {a["url"]: a.get("first_seen") for a in ((prev or {}).get("details") or {}).get("ncsc", [])}
    baseline = not seen
    for a in alerts:
        a["first_seen"] = seen[a["url"]] if a["url"] in seen else (None if baseline else ISO(NOW))
    fresh = [a for a in alerts if a["first_seen"] and a["first_seen"] >= ISO(NOW - dt.timedelta(hours=72))]
    level = "watch" if len(nz) >= 2 or fresh else "normal"
    what = tracker + ("; new NCSC NZ alert: " + fresh[0]["title"] if fresh else "; no new NCSC NZ alert in the last 72 hours") + "."
    return level, what, ISO(NOW), {"nz_incidents": nz_list, "ncsc": alerts,
                                   "glance": glance(str(len(nz)), "confirmed NZ incidents in 7 days (watch at 2)")}


# ---------------------------------------------------------------- New Zealand

CAN_WATCH = re.compile(r"low residual|grid emergency|insufficient generation|warning notice|\bWRN\b|\bGEN\b", re.I)


def nz_power(prev, manual):
    url = INDICATORS_BY_ID["nz-power"]["source_url"]
    page = get(url).decode("utf-8", "replace")
    # The page lists the current year's notices in a table: a link to the PDF and a <time datetime> per row.
    # (Around New Year the last few days of the old year sit on the previous year's view.)
    items = []
    for tr in re.findall(r"<tr\b[\s\S]*?</tr>", page, re.I):
        a_ = re.search(r'<a\b[^>]*href="(https://static\.transpower\.co\.nz/public/interfaces/can/[^"]+)"[^>]*>([\s\S]*?)</a>', tr, re.I)
        t_ = re.search(r'<time\b[^>]*datetime="([^"]+)"', tr, re.I)
        if not (a_ and t_):
            continue
        title = strip(a_.group(2))
        items.append({"title": title[:200], "url": html.unescape(a_.group(1)), "date": ISO(parse_time(t_.group(1))), "flag": bool(CAN_WATCH.search(title))})
    if not items:
        raise RuntimeError("no dated notices found on Transpower page")
    items.sort(key=lambda a: a["date"], reverse=True)
    recent = [a for a in items if a["flag"] and a["date"] >= ISO(NOW - dt.timedelta(hours=72))]
    level = "watch" if recent else "normal"
    what = ("Transpower notice: " + recent[0]["title"] + "." if recent else "No low residual, grid emergency or warning notices from Transpower in the last 72 hours.")
    last = next((a for a in items if a["flag"]), None)
    label = "grid warnings in the last 72 hours" + (f"; last one {parse_time(last['date']).astimezone(NZ_TZ).strftime('%-d %b')}" if last else "")
    return level, what, ISO(NOW), {"notices": items[:15], "latest_flagged": {"title": last["title"], "date": last["date"]} if last else None,
                                   "glance": glance(str(len(recent)), label)}


# ---------------------------------------------------------------- New Zealand hazards

def nz_hazards(prev, manual):
    hdr = {"Accept": "application/vnd.geo+json;version=2"}
    q = get_json("https://api.geonet.org.nz/quake?MMI=6", headers=hdr)
    # GeoNet keeps withdrawn events in the feed with quality "deleted": they never count.
    recent = [f["properties"] for f in q.get("features", [])
              if f["properties"].get("quality") != "deleted" and parse_time(f["properties"]["time"]) > NOW - dt.timedelta(hours=24)]
    v = get_json("https://api.geonet.org.nz/volcano/val", headers=hdr)
    hot = [p["properties"] for p in v.get("features", []) if (p["properties"].get("level") or 0) >= 3]
    raised = [p["properties"] for p in v.get("features", []) if (p["properties"].get("level") or 0) >= 1]
    level = "watch" if recent or hot else "normal"
    bits = []
    if recent:
        k = max(recent, key=lambda p: p.get("mmi") or 0)
        bits.append(f"Strong earthquake: magnitude {k['magnitude']:.1f}, {k['locality']}")
    else:
        bits.append("No strong earthquakes (MMI 6 or more) in the last 24 hours")
    if hot:
        bits.append("Volcanic alert level 3 or higher at " + ", ".join(f"{p['volcanoTitle']} (level {p['level']})" for p in hot))
    else:
        bits.append("no volcano at alert level 3 or higher" + (" (" + ", ".join(f"{p['volcanoTitle']} level {p['level']}" for p in raised) + ")" if raised else ""))
    vb = [{"label": p["volcanoTitle"], "value": p["level"], "mark": 3, "max": 5, "text": f"level {p['level']}"} for p in sorted(raised, key=lambda p: -p["level"])][:4]
    g = glance(str(len(recent)), "strong earthquakes in 24 hours" + ("; volcano alert levels:" if vb else "; all volcanoes at level 0"), bars(vb, "above") if vb else None)
    return level, "; ".join(bits) + ".", ISO(NOW), {"quakes": recent[:3], "volcanoes": raised, "glance": g}


# ---------------------------------------------------------------- helpers and main

INDICATORS_BY_ID = {i["id"]: i for i in INDICATORS}
READERS = {"global-grids": global_grids, "food": food, "geopolitics": geopolitics, "space-weather": space_weather, "travel": travel, "outbreaks": outbreaks,
           "shipping": shipping, "fuel": fuel, "internet": internet, "cyber": cyber, "nz-power": nz_power, "nz-hazards": nz_hazards}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def month_name(ym):
    return f"{MONTHS[int(ym[5:7]) - 1]} {ym[:4]}"


def pct(x):
    return f"{'up' if x >= 0 else 'down'} {abs(x):.1f}%"


def parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def main():
    prev = {r["id"]: r for r in load("data/indicators.json", {"indicators": []})["indicators"]}
    manual = load("data/manual.json", {})
    out, errors = [], {}
    for ind in INDICATORS:
        p = prev.get(ind["id"])
        row = {k: ind[k] for k in ("id", "layer", "area", "source_name", "source_url", "threshold", "reach")}
        if ind.get("review_until") and ind["review_until"] >= NOW.date().isoformat():
            row["in_review_until"] = ind["review_until"]
        try:
            level, what, as_of, details = READERS[ind["id"]](p, manual)
            src = details.pop("source_url", None), details.pop("source_name", None), details.pop("checked", None)
            if src[0]:
                row["source_url"], row["source_name"] = src[0], src[1] or row["source_name"]
            g = details.pop("glance", None)
            row.update(level=level, what=what, as_of=as_of, glance=g, details=details, last_ok=src[2] or ISO(NOW), error=None)
        except Exception as e:
            errors[ind["id"]] = f"{type(e).__name__}: {str(e)[:160]}"
            if p:
                row.update({k: p.get(k) for k in ("level", "what", "as_of", "glance", "details", "last_ok")})
            else:
                row.update(level="stale", what="Not read yet.", as_of="", details={}, last_ok=None)
            row["error"] = errors[ind["id"]]
        # Freshness: our last good read older than max_age_h -> stale, whatever the level was.
        last = row.get("last_ok")
        if not last or parse_time(last) < NOW - dt.timedelta(hours=ind["max_age_h"]):
            row["level"] = "stale"
        # Act: only from data/manual.json, quoting an official instruction, and only until it expires.
        act = (manual.get("act") or {}).get(ind["id"])
        if act and parse_time(act["expires"]) > NOW:
            row.update(level="act", act={"quote": act["quote"], "by": act["by"], "url": act["url"], "set": act["set"]})
        row["not_meaning"] = ind["not_meaning"].get(row["level"] if row["level"] in ("normal", "watch") else "watch")
        out.append(row)
    data = {"generated_at": ISO(NOW), "layers": LAYERS, "indicators": out}
    with open("data/indicators.json", "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    meta = {"updated_at": ISO(NOW), "errors": errors,
            "counts": {lv: sum(1 for r in out if r["level"] == lv) for lv in ("normal", "watch", "act", "stale")}}
    with open("data/meta.json", "w") as f:
        json.dump(meta, f, indent=1)
    print(json.dumps(meta, indent=1))
    # The restricted Desk view. Never lets a failure there stop the public signals.
    try:
        import desk
        desk.write(out, prev, errors, NOW, get)
    except Exception as e:
        print(f"desk: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
