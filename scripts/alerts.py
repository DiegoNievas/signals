"""Sends Diego's phone alerts through Pushover. Runs every 15 minutes from .github/workflows/alerts.yml.

What sends an alert (agreed by Diego on 2 January 2027):
  - act: an entry in data/manual.json. Emergency priority: Pushover repeats it until it is acknowledged.
  - Official instruction seen: a new Emergency Mobile Alert (NEMA's public feed) or a MetService Red Warning.
    High priority. This is only a notice that an instruction exists; it never sets act.
  - A public signal moving to or from watch or act.
  - A daily summary at 8 am NZ time.

Nothing here changes a signal. State (what has been sent) is kept in data/alerts.json, committed only when it changes.
Needs the repo secrets PUSHOVER_TOKEN and PUSHOVER_USER; without them it logs what it would have sent.
"""
import datetime as dt, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

UA = "signals.diegonievas.com alerts (+https://signals.diegonievas.com)"
EMA = "https://alerthub.civildefence.govt.nz/rss/pwp"
METSERVICE = "https://alerts.metservice.com/cap/rss"
CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
STATE = "data/alerts.json"
NZ = ZoneInfo("Pacific/Auckland")
SUMMARY_HOUR = 8
SITE = "https://signals.diegonievas.com/"
LV = {"normal": "Normal", "watch": "Watch", "act": "Act", "stale": "No recent data"}

sent_any = False


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def push(title, message, priority=0, url=None, url_title=None):
    """priority: -1 quiet, 0 normal, 1 high (ignores quiet hours), 2 emergency (repeats until acknowledged)."""
    global sent_any
    token, user = os.environ.get("PUSHOVER_TOKEN"), os.environ.get("PUSHOVER_USER")
    print(f"[p{priority}] {title}: {message}" + (f" <{url}>" if url else ""))
    if not (token and user):
        print("  (no Pushover secrets: not sent)")
        return False
    data = {"token": token, "user": user, "title": title[:250], "message": message[:1024], "priority": priority}
    if url:
        data.update(url=url[:512], url_title=(url_title or "Open")[:100])
    if priority == 2:
        data.update(retry=120, expire=3600)   # every 2 minutes for up to an hour, until acknowledged
    req = urllib.request.Request("https://api.pushover.net/1/messages.json", data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        ok = json.loads(r.read()).get("status") == 1
    sent_any = sent_any or ok
    return ok


def text(el, tag):
    x = el.find(tag)
    return (x.text or "").strip() if x is not None and x.text else ""


def official(state, errors):
    """New EMAs and MetService Red Warnings. Returns the ids currently in the feeds."""
    seen, current = set(state.get("official_seen", [])), []
    try:
        for it in ET.fromstring(get(EMA)).iter("item"):
            gid = text(it, "guid") or text(it, "link") or text(it, "title")
            current.append(gid)
            if gid not in seen and state.get("initialised"):
                push("Emergency Mobile Alert issued", f"{text(it, 'title')}\n\n{text(it, 'description')}\n\nSource: NEMA Emergency Mobile Alert feed. "
                     "Follow the alert's own instructions. Signals has not set act.", 1, text(it, "link") or EMA, "Read the alert")
    except Exception as e:
        errors.append(f"EMA feed: {e}")
    try:
        for it in ET.fromstring(get(METSERVICE)).iter("item"):
            title, gid = text(it, "title"), text(it, "guid")
            if not re.search(r"\bRed\b", title):
                continue
            current.append(gid)
            if gid in seen or not state.get("initialised"):
                continue
            area, instr, link = "", "", text(it, "link")
            try:   # the full CAP message has the area and MetService's own "Action:" wording
                info = ET.fromstring(get(link)).find(CAP + "info")
                area = text(info.find(CAP + "area"), CAP + "areaDesc")
                instr = text(info, CAP + "instruction")
            except Exception:
                pass
            push(f"MetService {title}" + (f": {area}" if area else ""),
                 "\n\n".join(x for x in (text(it, "description"), instr, "Source: MetService. Signals has not set act.") if x),
                 1, "https://www.metservice.com/warnings/home", "MetService warnings")
    except Exception as e:
        errors.append(f"MetService feed: {e}")
    # keep ids still in a feed plus recent ones, so a reissued id isn't sent twice
    state["official_seen"] = list(dict.fromkeys(current + list(seen)))[:300]


def acts(state):
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manual = {k: a for k, a in (json.load(open("data/manual.json")).get("act") or {}).items()
              if not a.get("expires") or a["expires"] >= now}   # an expired instruction no longer counts
    ind = {r["id"]: r for r in json.load(open("data/indicators.json"))["indicators"]}
    done = state.get("act_sent", {})
    for key, a in manual.items():
        sig = f"{key}|{a.get('set')}|{a.get('quote')}"
        if done.get(key) == sig:
            continue
        area = ind.get(key, {}).get("area", key)
        push(f"ACT: {area}", f"“{a.get('quote')}” — {a.get('by')}\n\nAn official instruction has been added to Signals. Open it to read the source.",
             2, a.get("url") or SITE, "Read the official instruction")
        done[key] = sig
    for key in [k for k in done if k not in manual]:
        push(f"Act ended: {ind.get(key, {}).get('area', key)}", "The official instruction has been removed or has expired on Signals.", 0, SITE, "Signals")
        del done[key]
    state["act_sent"] = done


def levels(state):
    rows = json.load(open("data/indicators.json"))["indicators"]
    old, new = state.get("levels", {}), {}
    for r in rows:
        lv = r["level"]
        new[r["id"]] = lv if lv != "stale" else old.get(r["id"], "stale")   # losing a read isn't a change of level
        was = old.get(r["id"])
        if was is None or was == new[r["id"]] or not state.get("initialised"):
            continue
        if {was, new[r["id"]]} & {"watch", "act"}:
            review = " (new signal, in review)" if r.get("in_review_until") else ""
            push(f"{r['area']}: {LV.get(was, was)} → {LV.get(new[r['id']], new[r['id']])}{review}", r.get("what", ""), 0, SITE, "Signals")
    state["levels"] = new


def summary(state, now):
    local = now.astimezone(NZ)
    today = local.date().isoformat()
    if local.hour < SUMMARY_HOUR or state.get("summary_day") == today:
        return
    if not state.get("initialised"):
        state["summary_day"] = today
        return
    d = json.load(open("data/indicators.json"))
    rows = d["indicators"]
    flagged = [r for r in rows if r["level"] in ("watch", "act")]
    stale = [r for r in rows if r["level"] == "stale"]
    act = [r for r in rows if r["level"] == "act"]
    lines = [f"{len(flagged)} of {len(rows)} signals at watch" + (": " + ", ".join(r["area"] for r in flagged) if flagged else "") + "."]
    lines.append("An official body has asked people to act: " + ", ".join(r["area"] for r in act) + "." if act else "No official body is asking you to do anything.")
    if stale:
        lines.append("No recent data: " + ", ".join(r["area"] for r in stale) + ".")
    gen = dt.datetime.fromisoformat(d["generated_at"].replace("Z", "+00:00")).astimezone(NZ)
    lines.append(f"Data as of {gen:%-I:%M %p, %-d %b}.")
    if push("Signals: daily summary", "\n".join(lines), -1, SITE, "Signals"):
        state["summary_day"] = today
    elif not os.environ.get("PUSHOVER_TOKEN"):
        state["summary_day"] = today


def main():
    now = dt.datetime.now(dt.timezone.utc)
    if sys.argv[1:] == ["test"]:
        ok = push("Signals alerts are on", "This is a test. You'll get: act (repeats until you acknowledge it), Emergency Mobile Alerts and MetService Red Warnings, "
                  "signals moving to or from watch, and a quiet summary at 8 am.", 0, SITE, "Signals")
        sys.exit(0 if ok else 1)
    try:
        state = json.load(open(STATE))
    except FileNotFoundError:
        state = {}
    before = json.dumps(state, sort_keys=True)
    errors = []
    acts(state)   # first: the most important
    official(state, errors)
    levels(state)
    summary(state, now)
    if not state.get("initialised"):
        state["initialised"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")   # first run records what exists without sending
    state["errors"] = errors
    if json.dumps(state, sort_keys=True) != before:
        json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)
    for e in errors:
        print("error:", e, file=sys.stderr)


if __name__ == "__main__":
    main()
