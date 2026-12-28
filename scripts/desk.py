"""Data for the restricted Desk view: how close each signal is to its line, level history and run health,
and trial signals that aren't on the public page yet.

Called from collect.py after the public rows are built. Writes desk/data/desk.json, history.json and trials.json.
On the site, everything under /desk/ is served only to signed-in users with the "desk" role (netlify.toml).
These files are also in the public repo, like the rest of the collected data, so nothing here may be secret.
Assessments and unconfirmed leads are private: they live in Netlify Blobs (store "desk"), never in this repo.
"""
import datetime as dt, json, re, statistics

LEVEL_ORDER = ["low", "moderate", "high", "very high"]


def _since(iso, now, days):
    return iso and iso >= (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def gauges(row, now):
    """Each signal's figures against its written line. bad = "above" (watch at or over the line) or "below"."""
    d, g = row.get("details") or {}, row.get("glance") or {}
    i = row["id"]
    out = []
    add = lambda label, value, line, bad, unit="": out.append({"label": label, "value": value, "line": line, "bad": bad, "unit": unit})
    if i == "global-grids":
        add("Areas at high risk", int(g.get("big") or 0), 1, "above")
    elif i == "food":
        if d.get("yoy_pct") is not None: add("Rise on a year earlier", d["yoy_pct"], 10, "above", "%")
        if d.get("mom_pct") is not None: add("Rise in one month", d["mom_pct"], 5, "above", "%")
    elif i == "geopolitics":
        if d.get("value") is not None: add("Index", d["value"], d.get("p90_10y"), "above")
    elif i == "travel":
        add("Raised to Do not travel, 7 days", sum(1 for r in d.get("raised", []) if _since(r.get("seen"), now, 7)), 1, "above")
    elif i == "outbreaks":
        stated = [r.get("global_risk") for r in d.get("reports", []) if r.get("global_risk")]
        top = max((LEVEL_ORDER.index(s) for s in stated), default=-1)
        add("Highest global risk stated (1 low … 4 very high)", top + 1, 3, "above")
    elif i == "space-weather":
        add("Highest scale now", max(d.get("G", 0), d.get("S", 0), d.get("R", 0)), 3, "above")
        add("Geomagnetic forecast", d.get("G_forecast_max", 0), 4, "above")
    elif i == "shipping":
        for it in (g.get("viz") or {}).get("items", []):
            add(it["label"], it["value"], 60, "below", "%")
    elif i == "fuel":
        for it in (g.get("viz") or {}).get("items", []):
            add(it["label"], it["value"], it["mark"], "below", " days")
    elif i == "internet":
        add("National outages, 24 h", d.get("events", 0), 1, "above")
    elif i == "cyber":
        add("NZ incidents, 7 days", len(d.get("nz_incidents", [])), 2, "above")
        add("New NCSC NZ alerts, 72 h", sum(1 for a in d.get("ncsc", []) if _since(a.get("first_seen"), now, 3)), 1, "above")
    elif i == "nz-power":
        add("Grid warnings, 72 h", sum(1 for a in d.get("notices", []) if a.get("flag") and _since(a.get("date"), now, 3)), 1, "above")
    elif i == "nz-hazards":
        add("Strongest quake, 24 h (MMI)", max([q.get("mmi") or 0 for q in d.get("quakes", [])] or [0]), 6, "above")
        add("Highest volcano alert level", max([v.get("level") or 0 for v in d.get("volcanoes", [])] or [0]), 3, "above")
    for o in out:  # closeness: 1.0 means at the line; above 1 means past it
        v, l = o["value"], o["line"]
        if l in (None, 0) or v is None:
            o["closeness"] = None
        elif o["bad"] == "above":
            o["closeness"] = round(v / l, 3)
        else:
            o["closeness"] = round(l / v, 3) if v > 0 else 9.99
    return out


def update_history(h, rows, gauge_by_id, prev_rows, errors, now):
    iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    h = h or {}
    runs = (h.get("runs") or []) + [{"at": iso, "errors": errors, "counts": {lv: sum(1 for r in rows if r["level"] == lv) for lv in ("normal", "watch", "act", "stale")}}]
    changes = h.get("changes") or []
    for r in rows:
        p = prev_rows.get(r["id"])
        if p and p.get("level") != r["level"]:
            changes.append({"at": iso, "id": r["id"], "area": r["area"], "from": p.get("level"), "to": r["level"]})
    daily = h.get("daily") or {}
    daily[now.strftime("%Y-%m-%d")] = {r["id"]: {"level": r["level"], "gauge": {o["label"]: o["value"] for o in gauge_by_id.get(r["id"], [])}} for r in rows}
    keep = sorted(daily)[-90:]
    return {"updated_at": iso, "runs": runs[-120:], "changes": changes[-300:], "daily": {k: daily[k] for k in keep}}


def desk_rows(rows, gauge_by_id, hist, now):
    """Per signal: its gauges with the value about a week ago, and since when it has been at its level."""
    days = sorted(hist["daily"])
    week = next((d for d in reversed(days) if d <= (now - dt.timedelta(days=7)).strftime("%Y-%m-%d")), days[0] if days else None)
    out = []
    for r in rows:
        since = None
        for d in reversed(days):
            if hist["daily"][d].get(r["id"], {}).get("level") != r["level"]:
                break
            since = d
        for c in reversed(hist["changes"]):
            if c["id"] == r["id"]:
                since = c["at"][:10] if (since is None or c["at"][:10] > since) else since
                break
        g = []
        for o in gauge_by_id.get(r["id"], []):
            before = ((hist["daily"].get(week) or {}).get(r["id"]) or {}).get("gauge", {}).get(o["label"]) if week and week != now.strftime("%Y-%m-%d") else None
            g.append({**o, "week_ago": before, "week_ago_date": week if before is not None else None})
        out.append({"id": r["id"], "area": r["area"], "layer": r["layer"], "level": r["level"], "since": since,
                    "in_review_until": r.get("in_review_until"), "error": r.get("error"), "gauges": g})
    return out


# ---------------------------------------------------------------- trial signals

def trial_travel_l3(rows, prev_rows, prev_trial, now):
    """MFAT raising any destination to level 3 (Avoid non-essential travel) or level 4."""
    cur = next((r for r in rows if r["id"] == "travel"), None)
    if not cur or cur["level"] == "stale":
        raise RuntimeError("travel signal not read")
    now_lv = (cur.get("details") or {}).get("levels") or {}
    before = ((prev_rows.get("travel") or {}).get("details") or {}).get("levels") or {}
    names = {"high": "Avoid non-essential travel", "avoid": "Do not travel"}
    rank = {"normal": 0, "low": 1, "medium": 2, "high": 3, "avoid": 4}
    raised = [r for r in (prev_trial or {}).get("raised", []) if _since(r["seen"], now, 30)]
    if before:
        for k, lv in now_lv.items():
            if rank.get(lv, 0) >= 3 and rank.get(lv, 0) > rank.get(before.get(k), 0):
                raised.append({"name": k, "to": names.get(lv, lv), "seen": now.strftime("%Y-%m-%dT%H:%M:%SZ")})
    recent = [r for r in raised if _since(r["seen"], now, 7)]
    n3 = sum(1 for v in now_lv.values() if v == "high")
    return {
        "level": "watch" if recent else "normal",
        "what": (f"Raised in the last 7 days: " + ", ".join(f"{r['name']} (to {r['to']})" for r in recent) + "." if recent
                 else f"No destination raised to level 3 or 4 in the last 7 days. {n3} destinations are at level 3." if before
                 else "First reading: the next ones will show raises."),
        "glance": {"big": str(len(recent)), "label": "raised to level 3 or 4, last 7 days"},
        "raised": raised,
    }


# The risk itself must be stated as high: "risk … remains very high", "risk is assessed as high". Not "high levels of travel".
RISK_ANY = re.compile(r"\brisk\b[^.;]{0,160}?\b(?:is|remains|was|as|considered)\s+(very high|high)\b", re.I)


def trial_who_any_high(rows, prev_trial, now, get):
    """WHO reports from the last 30 days that rate any risk high or very high, at any level (national, regional, a group of countries)."""
    cur = next((r for r in rows if r["id"] == "outbreaks"), None)
    if not cur or cur["level"] == "stale":
        raise RuntimeError("outbreaks signal not read")
    cache = {r["id"]: r for r in (prev_trial or {}).get("reports", [])}
    import html as _h
    out = []
    for rep in (cur.get("details") or {}).get("reports", []):
        c = cache.get(rep["id"])
        if not c:
            t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", get(rep["url"]).decode("utf-8", "replace"))))
            i = t.find("WHO risk assessment")
            sent = None
            if i >= 0:
                for s in re.split(r"(?<=[.])\s+(?=[A-Z])", t[i + 19:i + 6000])[:12]:
                    if RISK_ANY.search(s) and not re.search(r"\b(low|moderate) to high\b", s, re.I):
                        sent = s.strip()[:420]
                        break
            c = {"id": rep["id"], "title": rep["title"], "date": rep["date"], "url": rep["url"], "quote": sent}
        out.append(c)
    hits = [r for r in out if r.get("quote")]
    return {
        "level": "watch" if hits else "normal",
        "what": (f"{len(hits)} report{'s' if len(hits) != 1 else ''} in the last 30 days rate a risk high or very high somewhere." if hits
                 else "No report in the last 30 days rates any risk high or very high."),
        "glance": {"big": str(len(hits)), "label": "WHO reports with a high or very high risk, any level, 30 days",
                   "list": [{"title": f"{r['title']} ({r['date']})", "text": r["quote"], "url": r["url"]} for r in hits]},
        "reports": out,
    }


def trial_gpr_daily(get):
    """Daily Geopolitical Risk Index: the 7-day average against the 90th percentile of 7-day averages over the previous ten years."""
    import xlrd
    book = xlrd.open_workbook(file_contents=get("https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls", timeout=90))
    sh = book.sheet_by_index(0)
    head = [str(c.value).strip().upper() for c in sh.row(0)]
    iday, ig = head.index("DAY"), head.index("GPRD")
    ser = []
    for r in range(1, sh.nrows):
        v = sh.cell_value(r, ig)
        if v in ("", None):
            continue
        ser.append((str(sh.cell_value(r, iday))[:8], float(v)))
    ser.sort()
    ma = [(ser[k][0], sum(v for _, v in ser[k - 6:k + 1]) / 7) for k in range(6, len(ser))]
    last_day, last = ma[-1]
    window = [v for _, v in ma[-(3650 + 7):-7]]
    p90 = statistics.quantiles(window, n=10)[-1]
    day = f"{last_day[:4]}-{last_day[4:6]}-{last_day[6:]}"
    return {
        "level": "watch" if last > p90 else "normal",
        "what": f"7-day average {last:.0f} to {day}; the 90th percentile of the previous ten years is {p90:.0f}.",
        "glance": {"big": f"{last:.0f}", "label": f"7-day average to {day} (line {p90:.0f})",
                   "viz": {"type": "spark", "points": [round(v, 1) for _, v in ma[-90:]], "from": ma[-90][0][:6][:4] + "-" + ma[-90][0][4:6], "to": last_day[:4] + "-" + last_day[4:6],
                           "mark": round(p90, 1), "mark_label": "line"}},
        "as_of": day,
    }


TRIALS = [
    {"id": "travel-l3", "name": "Travel advice: level 3 raises", "source_name": "SafeTravel (MFAT)", "source_url": "https://www.safetravel.govt.nz/destinations",
     "rule": "Watch if MFAT raises any destination to level 3 (Avoid non-essential travel) or level 4 in the last 7 days.",
     "why": "Tests whether the public travel signal should also count level 3 raises."},
    {"id": "who-any-high", "name": "Outbreaks: high risk at any level", "source_name": "WHO Disease Outbreak News", "source_url": "https://www.who.int/emergencies/disease-outbreak-news",
     "rule": "Watch if a WHO report from the last 30 days rates any risk high or very high, at national, regional or country-group level.",
     "why": "Tests whether outbreaks like Ebola, which WHO rates by country group rather than globally, should count."},
    {"id": "gpr-daily", "name": "Geopolitical tension, daily", "source_name": "Daily Geopolitical Risk Index (Caldara and Iacoviello)", "source_url": "https://www.matteoiacoviello.com/gpr.htm",
     "rule": "Watch if the 7-day average of the daily index is above the 90th percentile of 7-day averages over the previous ten years.",
     "why": "Tests a faster version of the monthly tension signal."},
]


def run_trials(rows, prev_rows, prev_trials, now, get):
    prev = {t["id"]: t for t in (prev_trials or {}).get("trials", [])}
    out = []
    for t in TRIALS:
        p = prev.get(t["id"]) or {}
        try:
            if t["id"] == "travel-l3":
                r = trial_travel_l3(rows, prev_rows, p, now)
            elif t["id"] == "who-any-high":
                r = trial_who_any_high(rows, p, now, get)
            else:
                r = trial_gpr_daily(get)
            out.append({**t, **r, "last_ok": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "error": None})
        except Exception as e:
            out.append({**t, **{k: p.get(k) for k in ("level", "what", "glance", "raised", "reports", "last_ok")}, "error": f"{type(e).__name__}: {str(e)[:140]}"})
    return {"updated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "trials": out}


def write(rows, prev_rows, errors, now, get, folder="desk/data"):
    import os
    os.makedirs(folder, exist_ok=True)
    def load(name, d):
        try:
            return json.load(open(f"{folder}/{name}"))
        except (FileNotFoundError, ValueError):
            return d
    def save(name, obj):
        with open(f"{folder}/{name}", "w") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
    gauge_by_id = {r["id"]: (gauges(r, now) if r["level"] != "stale" else []) for r in rows}
    hist = update_history(load("history.json", {}), rows, gauge_by_id, prev_rows, errors, now)
    save("history.json", hist)
    save("desk.json", {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "signals": desk_rows(rows, gauge_by_id, hist, now)})
    save("trials.json", run_trials(rows, prev_rows, load("trials.json", {}), now, get))
    try:
        import news
        save("news.json", news.collect(get, load("news.json", {}), now))
    except Exception as e:
        print(f"news: {type(e).__name__}: {e}")
