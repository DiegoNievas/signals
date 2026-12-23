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


# ---------------------------------------------------------------- paths into NZ

CHOKES = [("Suez", "Suez Canal"), ("Mandeb", "Bab el-Mandeb"), ("Hormuz", "Strait of Hormuz"), ("Malacca", "Malacca Strait"), ("Taiwan", "Taiwan Strait")]
ARC = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"


def day(v):
    """PortWatch dates: a DateOnly string ("2026-12-20") today, epoch milliseconds in older layers."""
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
    return str(v)[:10]


def shipping(prev, manual):
    ids = get_json(f"{ARC}/PortWatch_chokepoints_database/FeatureServer/0/query?where=1%3D1&outFields=portid,portname&returnGeometry=false&f=json")
    names = {f["attributes"]["portid"]: f["attributes"]["portname"] for f in ids.get("features", [])}
    found, lines, low, items = [], [], [], []
    since = (NOW - dt.timedelta(days=400)).strftime("%Y-%m-%d")
    latest = None
    for key, label in CHOKES:
        pid = next((p for p, n in names.items() if key.lower() in (n or "").lower()), None)
        if not pid:
            lines.append(f"{label}: not found in PortWatch")
            continue
        where = urllib.parse.quote(f"portid = '{pid}' AND date >= DATE '{since}'")
        rows, off = [], 0
        while True:
            j = get_json(f"{ARC}/Daily_Chokepoints_Data/FeatureServer/0/query?where={where}&outFields=date,n_total&orderByFields=date&resultOffset={off}&resultRecordCount=1000&f=json", timeout=60)
            feats = j.get("features", [])
            rows += [(day(f["attributes"]["date"]), f["attributes"]["n_total"] or 0) for f in feats]
            if len(feats) < 1000:
                break
            off += 1000
        rows.sort()
        if len(rows) < 60:
            lines.append(f"{label}: not enough data")
            continue
        last7 = [v for _, v in rows[-7:]]
        base = [v for _, v in rows[-372:-7]]
        ratio = (sum(last7) / 7) / (sum(base) / len(base)) if sum(base) else None
        d = day(rows[-1][0])
        latest = max(latest or d, d)
        found.append(label)
        if ratio is not None:
            lines.append(f"{label}: {ratio * 100:.0f}% of its usual traffic")
            items.append({"label": label, "value": round(ratio * 100), "mark": 60, "max": 150, "text": f"{ratio * 100:.0f}%"})
            if ratio < 0.6:
                low.append(label)
    if not found:
        raise RuntimeError("no chokepoints read")
    level = "watch" if low else "normal"
    what = ("Traffic is well below usual at " + ", ".join(low) + ". " if low else "Traffic through the main chokepoints is within its usual range. ") + "; ".join(lines) + " (last 7 days of data against the year before)."
    worst = min(items, key=lambda i: i["value"]) if items else None
    g = glance(worst["text"] if worst else "–", f"{worst['label']}: ships passing vs the year before" if worst else "no data", bars(items, "below"))
    return level, what, latest, {"low": low, "glance": g}


MSO = {"petrol": 28, "diesel": 21, "jet fuel": 24}


def fuel(prev, manual):
    src = INDICATORS_BY_ID["fuel"]["source_url"]
    try:
        page = get(src).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise RuntimeError("MBIE's site refuses automated requests (HTTP 403 from its bot protection)") from e
        raise
    text = strip(page)
    as_of = None
    m = re.search(r"as at[^.]{0,40}?(\d{1,2} [A-Z][a-z]+(?: \d{4})?)", text)
    if m:
        as_of = m.group(1)
    rows = {}
    for tr in re.findall(r"<tr[\s\S]*?</tr>", page, re.I):
        cells = [strip(c) for c in re.findall(r"<t[hd][^>]*>([\s\S]*?)</t[hd]>", tr, re.I)]
        if cells:
            rows[cells[0].lower()] = cells[1:]
    def nums(key):
        k = next((r for r in rows if r.startswith(key)), None)
        if not k:
            raise RuntimeError(f"row '{key}' not found on MBIE page")
        vals = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", " ".join(rows[k]))]
        return vals[-3:]  # petrol, diesel, jet fuel (ignore a ship count if present)
    inc, eez = nums("in-country"), nums("on water within")
    total = nums("total")
    low, parts = [], []
    for i, f in enumerate(["petrol", "diesel", "jet fuel"]):
        near = inc[i] + eez[i]
        parts.append(f"{f.capitalize()}: {near:.1f} days in or near NZ (minimum {MSO[f]}), {total[i]:.1f} including ships further out")
        if near < MSO[f]:
            low.append(f)
    level = "watch" if low else "normal"
    what = ("Below the minimum stockholding level for " + " and ".join(low) + ". " if low else "All fuels are at or above their minimum stockholding level. ") + ". ".join(parts) + "."
    items = [{"label": f.capitalize(), "value": round(inc[i] + eez[i], 1), "mark": MSO[f], "max": 60, "text": f"{inc[i] + eez[i]:.0f} days"}
             for i, f in enumerate(["petrol", "diesel", "jet fuel"])]
    worst = min(items, key=lambda i: i["value"] - i["mark"])
    g = glance(worst["text"], f"{worst['label'].lower()} in or near NZ (minimum {worst['mark']})", bars(items, "below"))
    return level, what, as_of or "", {"in_country": inc, "within_eez": eez, "total": total, "low": low, "glance": g}


def internet(prev, manual):
    until = int(NOW.timestamp())
    notes, hits = [], 0
    j = get_json(f"https://api.ioda.inetintel.cc.gatech.edu/v2/outages/events?entityType=country&entityCode=NZ&from={until - 86400}&until={until}&format=codf", timeout=60)
    if j.get("error"):
        raise RuntimeError(f"IODA error: {j['error']}")
    since = until - 86400
    ev = [e for e in (j.get("data") or []) if e.get("start", 0) + (e.get("duration") or 0) >= since and e.get("start", 0) <= until]
    hits += len(ev)
    notes.append(f"IODA: {len(ev)} country-level outage event{'s' if len(ev) != 1 else ''} in the last 24 hours")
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
                                                    "glance": glance(str(hits), "national outages detected, last 24 hours")}


def cyber(prev, manual):
    inc = get_json("https://cyber.diegonievas.com/data/incidents.json")
    cut = (NOW - dt.timedelta(days=7)).date().isoformat()
    nz = [r for r in inc if r.get("country") == "New Zealand" and r.get("date", "") >= cut]
    nz_list = [{"target": r["target"], "date": r["date"], "url": r["source_url"]} for r in nz]
    tracker = f"{len(nz)} confirmed incident{'s' if len(nz) != 1 else ''} in New Zealand in the last 7 days on the tracker"
    try:
        page = get("https://www.ncsc.govt.nz/alerts/").decode("utf-8", "replace")
        alerts = links(page, "https://www.ncsc.govt.nz/alerts/", "/alerts/")
        alerts = [a for a in alerts if urllib.parse.urlparse(a["url"]).path.rstrip("/") != "/alerts"][:10]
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
READERS = {"global-grids": global_grids, "food": food, "geopolitics": geopolitics, "space-weather": space_weather,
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


if __name__ == "__main__":
    main()
