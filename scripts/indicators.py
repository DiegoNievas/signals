"""The ten Wave 1 indicators: what each one is, where it comes from, and its written thresholds.

Every threshold here is also written out in UPDATING.md. Change both together.
Levels: normal, watch, act, stale. The collector never sets "act" on its own: only an entry in
data/manual.json that quotes an official instruction word for word can do that.
"""

# Layers, in the order the site shows them.
LAYERS = [
    {"id": "global", "name": "Global drivers", "blurb": "Pressures building elsewhere in the world."},
    {"id": "path", "name": "Paths into NZ", "blurb": "Whether a global pressure can actually reach New Zealand."},
    {"id": "nz", "name": "New Zealand", "blurb": "What people here would notice day to day."},
]

# max_age_h: how long since our last successful read before the indicator shows "stale".
# This is about our collection working, not about how often the source publishes.
INDICATORS = [
    {
        "id": "global-grids", "layer": "global", "area": "Power grids overseas",
        "source_name": "NERC Winter Reliability Assessment (manual entry)",
        "source_url": "https://www.nerc.com/our-work/assessments/winter-reliability-assessments",
        "max_age_h": 24 * 200,
        "threshold": "Watch if the latest NERC seasonal assessment rates any North American area at high risk of supply shortfall. Elevated risk alone stays normal.",
        "reach": "No direct path. New Zealand's grid isn't connected to any other country's grid. Effects would come indirectly, through prices or supply chains.",
        "not_meaning": {"normal": "It doesn't mean no blackouts overseas: local outages happen every season.",
                         "watch": "It doesn't mean blackouts are certain, or that anything changes for New Zealand's power supply."},
    },
    {
        "id": "food", "layer": "global", "area": "World food prices",
        "source_name": "FAO Food Price Index",
        "source_url": "https://www.fao.org/worldfoodsituation/foodpricesindex/en/",
        "max_age_h": 24 * 10,
        "threshold": "Watch if the index is 10% or more above the same month a year earlier, or rose 5% or more in one month.",
        "reach": "New Zealand is a big food exporter, but imported staples and global commodity prices feed into supermarket prices here within months.",
        "not_meaning": {"normal": "It doesn't mean prices here are falling: local costs also drive supermarket prices.",
                         "watch": "It doesn't mean shortages. It means prices are rising faster than usual."},
    },
    {
        "id": "geopolitics", "layer": "global", "area": "Geopolitical tension",
        "source_name": "Geopolitical Risk Index (Caldara and Iacoviello)",
        "source_url": "https://www.matteoiacoviello.com/gpr.htm",
        "max_age_h": 24 * 10,
        "threshold": "Watch if the latest monthly value is above the 90th percentile of the previous 120 months.",
        "reach": "Indirect. Tension shows up in New Zealand through fuel prices, shipping routes, trade and cyber activity, which have their own indicators here.",
        "not_meaning": {"normal": "It doesn't mean the world is calm. It means news coverage of conflict and threats is within its usual range.",
                         "watch": "It measures how much the news talks about wars and threats. It is not a forecast of war."},
    },
    {
        "id": "travel", "layer": "global", "area": "Overseas travel advice",
        "source_name": "SafeTravel (Ministry of Foreign Affairs and Trade)",
        "source_url": "https://www.safetravel.govt.nz/destinations",
        "max_age_h": 24,
        "review_until": "2027-01-06",
        "threshold": "Watch if MFAT raises any destination to \"Do not travel\" (level 4 of 4). Watch lasts 7 days from the first collection that shows the change.",
        "reach": "Direct for New Zealanders overseas or planning to travel. \"Do not travel\" advice affects travel insurance and how much help MFAT can give there.",
        "not_meaning": {"normal": "It doesn't mean everywhere is safe. Many destinations already carry \"Do not travel\" advice; this light changes only when one is added.",
                         "watch": "It doesn't mean any danger in New Zealand. It is advice for people travelling to that destination."},
    },
    {
        "id": "outbreaks", "layer": "global", "area": "Disease outbreaks",
        "source_name": "WHO Disease Outbreak News",
        "source_url": "https://www.who.int/emergencies/disease-outbreak-news",
        "max_age_h": 24,
        "review_until": "2027-01-06",
        "threshold": "Watch if a WHO Disease Outbreak News report published in the last 30 days assesses the global risk as high or very high.",
        "reach": "Outbreaks reach New Zealand mainly through travel. Health New Zealand and the Ministry of Health lead the response here.",
        "not_meaning": {"normal": "It doesn't mean there are no outbreaks: WHO reports several each month, and some are serious where they happen.",
                         "watch": "It doesn't mean the disease is in New Zealand. For advice here, follow Health New Zealand."},
    },
    {
        "id": "space-weather", "layer": "global", "area": "Space weather",
        "source_name": "NOAA Space Weather Prediction Center",
        "source_url": "https://www.swpc.noaa.gov/noaa-scales-explanation",
        "max_age_h": 12,
        "threshold": "Watch if any current NOAA scale (geomagnetic, solar radiation or radio blackout) is at level 3 or higher, or a geomagnetic storm of G4 or higher is forecast for the next three days.",
        "reach": "Direct but rare. Strong geomagnetic storms can affect power grids, GPS and radio everywhere, including New Zealand.",
        "not_meaning": {"normal": "Minor storms (G1 and G2) are common and bring auroras, not disruption.",
                         "watch": "It doesn't mean outages. Grid operators plan for storms like this."},
    },
    {
        "id": "shipping", "layer": "path", "area": "Shipping chokepoints",
        "source_name": "IMF PortWatch",
        "source_url": "https://portwatch.imf.org/",
        "max_age_h": 24 * 4,
        "threshold": "Watch if ship transits through the Suez Canal, Bab el-Mandeb, Strait of Hormuz, Malacca Strait or Taiwan Strait over the last 7 days of data fall below 60% of that chokepoint's daily average for January to October 2023, a fixed baseline.",
        "reach": "Most of New Zealand's fuel and many imported goods arrive by sea. A blocked chokepoint means longer voyages, higher freight costs and delays weeks later.",
        "not_meaning": {"normal": "It doesn't mean no delays: individual ships and ports still have problems.",
                         "watch": "It doesn't mean shortages here. Ships reroute; the usual effect is cost and delay, not empty shelves."},
    },
    {
        "id": "fuel", "layer": "path", "area": "Fuel stocks",
        "source_name": "MBIE fuel stock and shipping updates",
        "source_url": "https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-generation-and-markets/liquid-fuel-market/fuel-supply-disruption-response/fuel-stock-and-shipping-updates",
        "max_age_h": 24 * 4,
        "threshold": "Watch if, in two MBIE updates in a row, in-country stock plus ships within New Zealand waters is below the level of cover the minimum stockholding obligation requires for the same fuel: 28 days for petrol, 21 for diesel, 24 for jet fuel. The obligation itself is a monthly average for each importer, so one snapshot isn't a breach.",
        "reach": "New Zealand imports all of its refined fuel. Stocks on hand are the buffer if shipping is disrupted.",
        "not_meaning": {"normal": "It doesn't mean fuel can't be disrupted, only that the buffer is at or above the legal minimum.",
                         "watch": "It doesn't mean fuel is running out, or that any importer has broken the rules. More ships are usually on the way: see the figures for fuel at sea."},
    },
    {
        "id": "internet", "layer": "path", "area": "Internet connectivity",
        "source_name": "IODA (Georgia Tech) and Cloudflare Radar",
        "source_url": "https://ioda.inetintel.cc.gatech.edu/country/NZ",
        "max_age_h": 12,
        "threshold": "Watch if IODA records a country-level outage event for New Zealand lasting an hour or more in the last 24 hours, or Cloudflare Radar lists a verified outage for New Zealand in the last 48 hours.",
        "reach": "New Zealand reaches the rest of the internet through a handful of undersea cables. Banking, payments and many services depend on them.",
        "not_meaning": {"normal": "It doesn't cover outages at a single provider or in one town, which these national measures can miss.",
                         "watch": "It doesn't mean the internet is down for everyone. Detected outages are often partial or regional."},
    },
    {
        "id": "cyber", "layer": "path", "area": "Cyber incidents",
        "source_name": "Cyber incident tracker and NCSC NZ alerts",
        "source_url": "https://cyber.diegonievas.com/",
        "max_age_h": 36,
        "threshold": "Watch if the cyber incident tracker lists two or more confirmed incidents in New Zealand in the last 7 days, or NCSC NZ has published a new alert in the last 72 hours.",
        "reach": "Direct and fast. Cyber incidents reach New Zealand organisations within hours, wherever the attacker is.",
        "not_meaning": {"normal": "It doesn't mean no attacks: many go unreported.",
                         "watch": "It doesn't mean you are at risk. Most incidents affect one organisation's data or services; follow any advice from that organisation."},
    },
    {
        "id": "nz-power", "layer": "nz", "area": "NZ power grid",
        "source_name": "Transpower customer advice notices",
        "source_url": "https://www.transpower.co.nz/system-operator/notices-and-reporting/customer-advice-notices-can",
        "max_age_h": 12,
        "threshold": "Watch if Transpower has issued a notice in the last 72 hours for a low residual situation, a grid emergency, insufficient generation or a warning notice.",
        "reach": "This is New Zealand's national grid, run by Transpower.",
        "not_meaning": {"normal": "It doesn't cover local outages from storms or faults, which your lines company reports.",
                         "watch": "A low residual notice asks the industry for more generation. It isn't a call for the public to act unless Transpower says so."},
    },
    {
        "id": "nz-hazards", "layer": "nz", "area": "Natural hazards",
        "source_name": "GeoNet",
        "source_url": "https://www.geonet.org.nz/",
        "max_age_h": 6,
        "threshold": "Watch if an earthquake of intensity MMI 6 (strong) or more was recorded in the last 24 hours, or any volcano is at alert level 3 or higher.",
        "reach": "New Zealand's own earthquakes and volcanoes, measured by GeoNet.",
        "not_meaning": {"normal": "Small felt earthquakes happen most days and don't change this indicator.",
                         "watch": "It doesn't mean danger where you are. For warnings and instructions, follow Civil Defence (NEMA)."},
    },
]

BY_ID = {i["id"]: i for i in INDICATORS}
