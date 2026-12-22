"""Last published values as a fallback when a source does not answer.

The *_cache.json files are git-ignored, so the GitHub Actions runner never has
them: one failed fetch there used to publish `null` and blank the card. The
last published live_data.js IS in the checkout, so a dataset that comes back
empty is taken from it and flagged `stale`. Its own `asOf` is left untouched,
so the page keeps showing the real date of the figures.
"""
import copy
import json

PREFIX = "const LIVE_DATA = "

# Datasets whose failure value is a stub with an empty list, not None
MAIN_LIST = {
    "usShareHistory": "history",
    "hyperscalerCapex": "companies",
    "acwiCountryWeights": "countries",
    "spyTop10": "top10",
    "worldValue": "history",
    "worldQuality": "history",
    "worldSmallCap": "history",
}


def load_published(path):
    """Dict of the last published live_data.js, {} if unreadable. Never raises."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        data, _ = json.JSONDecoder().raw_decode(text, text.index(PREFIX) + len(PREFIX))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as e:
        print(f"  ⚠ last published live_data.js not readable ({e}) — no fallback values")
        return {}


def is_missing(key, value):
    if not value:
        return True
    return key in MAIN_LIST and not value.get(MAIN_LIST[key])


def carry_over(key, value, published):
    """`value`, or the last published one flagged stale when `value` is empty."""
    if not is_missing(key, value):
        return value
    old = published.get(key)
    if not isinstance(old, dict) or is_missing(key, old):
        return value
    old = copy.deepcopy(old)
    if key == "regionalExpectedReturn":          # there `stale` lists the cached inputs
        if "all" not in (old.get("stale") or []):
            old["stale"] = (old.get("stale") or []) + ["all"]
    else:
        old["stale"] = True
        if isinstance(old.get("recon"), dict):   # largestStocks: the page reads recon.stale
            old["recon"]["stale"] = True
    print(f"  ⚠ {key}: no fresh data — last published values kept"
          f" (as of {old.get('asOf') or 'unknown date'})")
    return old


def us_cape_from_yields(valuation_yields):
    """(month, CAPE, 30-year mean) from the published earnings yield (= 100 / CAPE)."""
    ey = (valuation_yields or {}).get("earningsYield") or []
    if len(ey) < 360:
        return None
    capes = [100 / r["pct"] for r in ey[-360:]]
    return ey[-1]["date"], round(capes[-1], 1), round(sum(capes) / len(capes), 1)
