# Signals

Confirmed signals, NZ context, no catastrophising. A calm, source-checked view of the pressures that could disrupt everyday life in New Zealand.

- Site: https://signals.diegonievas.com (not live yet)
- Data: `data/indicators.json` (one row per indicator), `data/heard.json` ("Heard about this?" cards), `data/manual.json` (hand-maintained entries), `data/meta.json` (last run and any feed errors)
- Rules and thresholds: [UPDATING.md](UPDATING.md)
- Collect: `pip install xlrd==2.0.1 && python3 scripts/collect.py`
- Check: `python3 scripts/validate.py`

Not an official warning service. In an emergency follow NEMA and Civil Defence, or call 111.

Related: the [cyber incident tracker](https://cyber.diegonievas.com/), which also feeds the cyber indicator here.
