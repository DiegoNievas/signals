# How Signals is updated

These are the rules the site follows. Anyone updating it by hand should follow them too. Positioning: **confirmed signals, NZ context, no catastrophising.** Calibrated, not reassuring: each signal is shown exactly as serious as its confirmed sources say.

## Automatic collection

`.github/workflows/collect.yml` runs `scripts/collect.py` every four hours. It reads each source, applies the written thresholds below, runs `scripts/validate.py` and commits `data/indicators.json` and `data/meta.json` if anything changed. Netlify publishes every push.

- A reader that fails keeps its previous value. Once its last good read is older than the indicator's freshness window (`max_age_h` in `scripts/indicators.py`), it shows **stale**, never normal.
- The collector never sets **act**.
- Optional secret `CLOUDFLARE_API_TOKEN` (Radar read access) adds Cloudflare Radar as a second opinion for internet outages.

## Levels

| Level | Meaning |
|---|---|
| Normal | Within its usual range |
| Watch | Outside its usual range; worth knowing |
| Act | An official body is asking people to do something; the card quotes it word for word |
| Stale | Not read successfully within its freshness window |

## Wave 1 thresholds

These live in `scripts/indicators.py`; change both together, and never change a threshold to make a light go green.

| Layer | Indicator | Source | Threshold |
|---|---|---|---|
| Global drivers | Power grids overseas | [NERC Winter Reliability Assessment (manual entry)](https://www.nerc.com/our-work/assessments/winter-reliability-assessments) | Watch if the latest NERC seasonal assessment rates any North American area at high risk of supply shortfall. Elevated risk alone stays normal. |
| Global drivers | World food prices | [FAO Food Price Index](https://www.fao.org/worldfoodsituation/foodpricesindex/en/) | Watch if the index is 10% or more above the same month a year earlier, or rose 5% or more in one month. |
| Global drivers | Geopolitical tension | [Geopolitical Risk Index (Caldara and Iacoviello)](https://www.matteoiacoviello.com/gpr.htm) | Watch if the latest monthly value is above the 90th percentile of the previous 120 months. |
| Global drivers | Disease outbreaks *(in review until 6 January 2027)* | [WHO Disease Outbreak News](https://www.who.int/emergencies/disease-outbreak-news) | Watch if a WHO Disease Outbreak News report published in the last 30 days assesses the global risk as high or very high. |
| Global drivers | Space weather | [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/noaa-scales-explanation) | Watch if any current NOAA scale (geomagnetic, solar radiation or radio blackout) is at level 3 or higher, or a geomagnetic storm of G4 or higher is forecast for the next three days. |
| Global drivers | Overseas travel advice *(in review until 6 January 2027)* | [SafeTravel (Ministry of Foreign Affairs and Trade)](https://www.safetravel.govt.nz/destinations) | Watch if MFAT raises any destination to "Do not travel" (level 4 of 4). Watch lasts 7 days from the first collection that shows the change. |
| Paths into NZ | Shipping chokepoints | [IMF PortWatch](https://portwatch.imf.org/) | Watch if ship transits through the Suez Canal, Bab el-Mandeb, Strait of Hormuz, Malacca Strait or Taiwan Strait over the last 7 days of data fall below 60% of that chokepoint's daily average for January to October 2023, a fixed baseline. |
| Paths into NZ | Fuel stocks | [MBIE weekly fuel stock updates](https://catalogue.data.govt.nz/dataset/weekly-fuel-stock-updates) (data.govt.nz) | Watch if, in two MBIE updates in a row, in-country stock plus ships within New Zealand waters is below the level of cover the minimum stockholding obligation requires for the same fuel: 28 days for petrol, 21 for diesel, 24 for jet fuel. The obligation itself is a monthly average for each importer, so one snapshot isn't a breach. |
| Paths into NZ | Internet connectivity | [IODA (Georgia Tech) and Cloudflare Radar](https://ioda.inetintel.cc.gatech.edu/country/NZ) | Watch if IODA records a country-level outage event for New Zealand lasting an hour or more in the last 24 hours, or Cloudflare Radar lists a verified outage for New Zealand in the last 48 hours. |
| Paths into NZ | Cyber incidents | [Cyber incident tracker and NCSC NZ alerts](https://cyber.diegonievas.com/) | Watch if the cyber incident tracker lists two or more confirmed incidents in New Zealand in the last 7 days, or NCSC NZ has published a new alert in the last 72 hours. |
| New Zealand | NZ power grid | [Transpower customer advice notices](https://www.transpower.co.nz/system-operator/notices-and-reporting/customer-advice-notices-can) | Watch if Transpower has issued a notice in the last 72 hours for a low residual situation, a grid emergency, insufficient generation or a warning notice. |
| New Zealand | Natural hazards | [GeoNet](https://www.geonet.org.nz/) | Watch if an earthquake of intensity MMI 6 (strong) or more was recorded in the last 24 hours, or any volcano is at alert level 3 or higher. |

Notes on the thresholds:

- **Shipping** uses a fixed baseline, January to October 2023, because traffic at several chokepoints has been well below that level for long stretches since; a rolling "year before" baseline would gradually treat a long disruption as usual. Changed on 23 December 2026 (it was "the year before").
- **Shipping** is read from PortWatch's live service and, when that turns requests away (its quota is shared by every PortWatch user and ran out from 28 December 2026), from PortWatch's own download file of the same table. Same figures, same threshold; the Desk notes which was used.
- **Fuel** is read from MBIE's own data files on data.govt.nz (petrol, diesel and jet fuel days of supply, updated each Thursday). The MBIE web page with the same figures blocks automated reads. Switched on 29 December 2026; same figures and threshold. "Including ships further out" is the sum of MBIE's three categories.
- **Fuel** needs two MBIE updates in a row because the obligation is a monthly average of daily stock for each importer, measured against that importer's own demand; MBIE's figure is a national snapshot. Changed on 23 December 2026.
- **Internet** ignores IODA events shorter than an hour (15-minute blips were counting as national outages). Changed on 23 December 2026.
- **Disease outbreaks** uses only WHO's own statement of the global risk. Reports that give risk by country group (for example Ebola) are listed with WHO's wording but can't set watch on their own.

## New signals: "in review"

A new signal carries `review_until` in `scripts/indicators.py`, two weeks after it goes live. Until then the site tags it "In review" and leaves it out of the headline count, so its level and threshold can be checked against real readings first. Remove `review_until` (and the note in the table above) once it has been reviewed.

## Hand-maintained entries (`data/manual.json`)

- **global-grids:** update when NERC publishes a seasonal assessment (summer around May, winter around November). Record the date, the areas at elevated and high risk, and the page opened. `high_risk_areas` non-empty sets watch.
- **act:** only when an official body (NEMA, Civil Defence, Health NZ, Transpower, a council) asks the public to do something. Add `{"<indicator id>": {"quote": "<their words, exactly>", "by": "<who>", "url": "https://…", "set": "<ISO time>", "expires": "<ISO time, at most 14 days ahead>"}}`. Notify Diego whenever one is added.

## Phone alerts (`scripts/alerts.py`)

Agreed by Diego on 2 January 2027. A GitHub workflow (`alerts.yml`) runs every 15 minutes, and straight away when `data/manual.json` is pushed, and posts to a private Telegram channel (join by invite link; Diego can add or remove people). It never changes a signal.

- **act** (an entry in `data/manual.json`, not expired): posted 5 times, 2 minutes apart, marked 🔴. A second message when it is removed or expires.
- **Official instruction seen:** a new Emergency Mobile Alert on NEMA's public feed, or a MetService Red Warning (with MetService's own "Action:" wording). Marked 🟠. This only says an instruction exists; act is still set by hand, quoting it.
- **A public signal moving to or from watch or act**, with the tile's text. Losing a read (no recent data) is not a change.
- **Daily summary** at 8 am NZ time, posted silently (no notification sound).

What has been sent is kept in `data/alerts.json`. Needs the repo secret `TELEGRAM_TOKEN` (a bot that is an admin of the channel; the channel's id is found from the bot and kept in `data/alerts.json`); run the workflow by hand with "Send a test message" to check them.

## "Heard about this?" (`data/heard.json`)

A card is added only after its primary source has been opened. Each card has: the headline as it circulated and where it was seen; what the primary source says (numbers, dates, the official assessment); risk to NZ in plain words with the reason; what would change that; linked sources. Cards expire after 30 days.

## Source rules

- Accepted: government agencies, regulators, infrastructure operators, international bodies, established outlets and security publications.
- Not accepted: leak sites, forums, unverified social posts, AI-generated summaries, an aggregator without its original.
- Never infer a cause, a culprit or a link to NZ that the source doesn't state.
- A level that was wrong is corrected with a dated note in the commit message, not silently.

## Wave 2

Added one at a time, each shown as "in review" for two weeks. Added so far: overseas travel advice (MFAT SafeTravel) and WHO outbreaks, both on 23 December 2026. Still to come: tech blocs (chip export controls, data localisation laws, national AI or cloud mandates, platform or app bans, confirmed national AI choices by major companies), trade and sanctions, undersea cables, NZ water, NZ health, NZ payments.

## The Desk (restricted)

`/desk/` is a working view for invited readers only (Netlify Identity, role `desk`; anyone else is sent to `/signin/`). It never changes the public signals.

- **Early warning, trial signals, system health** come from the collector (`scripts/desk.py`) and are written to `desk/data/`. Those files are also in this public repo, so nothing in them may be secret.
- **Conflict news** (`scripts/news.py`, agreed by Diego on 29 December 2026, Desk only): war and armed-conflict headlines from RNZ, BBC, Al Jazeera and ABC (Australia) feeds plus GDELT, grouped by area with copies merged, kept 7 days. GDELT is read from its 15-minute bulk files (the last four hours each run, headlines included), not its search API, which turns GitHub's servers away; each run keeps the 60 conflict stories the most sites ran, at most 12 from one area. News reports, never a signal or a threshold, and never shown on the public page.
- **Trial signals** (`TRIALS` in `scripts/desk.py`) are candidates being tested. A trial never feeds the public page; promoting one to a public signal is a threshold decision for Diego, made in indicators.py and this file together.
- **Assessment and Being checked** are private notes kept outside the repo (`~/Claude/signals-desk/`) and uploaded with `python3 scripts/desk_notes.py <file> assessment|leads` to Netlify Blobs. They are judgement and unchecked reports: keep them labelled as such, cite the facts they draw on, and never copy them onto the public page.
- Access: invite people in Netlify → Identity. Only invited accounts get the `desk` role (`netlify/functions/identity-signup.mjs`).
