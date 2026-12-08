"""
foreign_ownership.py – How much of the US stock market foreigners own, and
whether its rise came from foreign buying or from rising prices.

Set up 2026-12-08 after the user heard on a podcast that foreign money
"massively supported" the US market, especially the Mag 7 / tech. Source:
Fed Financial Accounts (Z.1), table L.224 / F.224, via FRED, quarterly:
    BOGZ1LM263064105Q  rest of the world; US corporate equities; asset, market value
    BOGZ1FU263064105Q  same, transactions (net purchases, not seasonally adjusted)
    BOGZ1FR263064105Q  same, revaluation (price changes on the holdings)
    BOGZ1LM893064105Q  all sectors; corporate equities; asset, market value
    BOGZ1LM263164100Q  rest of the world; foreign corporate equities incl. foreign
                       fund shares; liability = US residents' holdings of foreign
                       equities
US-issued equities = all corporate equities held in the US accounts minus the
foreign equities US residents hold; the foreign share = foreign holdings / that.
(The liability series includes foreign fund shares, slightly wider than the
L.224 line: the share may be a little overstated; said in the note.)

Flows: the units of the FU series are checked against the identity
Δlevel ≈ transactions + revaluation (+ small "other volume changes"); if the
transactions come out 4x too large (annual rate) they are divided by 4.

Mag 7 / tech: no free source gives foreign holdings by stock. The page shows
an ESTIMATE only: today's foreign holdings × the Mag 7 share of the US market
(LD.mag7.usPct), i.e. assuming foreigners hold the US market at index
weights (largely true for index funds, not for active or strategic holders).

Cache foreign_ownership_cache.json (git-ignored), stale on fallback.
"""

import json
import os
import statistics
import time
from datetime import date

from valuation_yields import _fetch_fred_series, _quarter_end_month

ROW_LEVEL = "BOGZ1LM263064105Q"
ROW_FLOW = "BOGZ1FU263064105Q"
ROW_REVAL = "BOGZ1FR263064105Q"
ALL_LEVEL = "BOGZ1LM893064105Q"
US_HOLD_FOREIGN = "BOGZ1LM263164100Q"
SERIES = (ROW_LEVEL, ROW_FLOW, ROW_REVAL, ALL_LEVEL, US_HOLD_FOREIGN)
START_YEAR = 1952

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foreign_ownership_cache.json")

NOTE = (
    "Fed Financial Accounts (Z.1, tables L.224 / F.224, via FRED), quarterly, about one quarter of lag. "
    "Foreign holdings = US corporate equities held by the rest of the world (portfolio and other "
    "holdings recorded as equities, at market value). Share = foreign holdings / US-issued equities, "
    "the latter taken as all corporate equities in the accounts minus the foreign equities held by US "
    "residents (that series includes foreign fund shares, so the share may be slightly overstated). "
    "Net purchases = transactions; price effect = revaluation of the holdings; a small residual is "
    "other volume changes. Mag 7 figure = an estimate: foreign holdings × the Mag 7 share of the US "
    "market, assuming foreigners hold US stocks at index weights — no free source gives foreign "
    "holdings stock by stock."
)


def _fetch_raw():
    raw = {"fred": {}}
    for sid in SERIES:
        raw["fred"][sid] = _fetch_fred_series(sid)
        time.sleep(1)                      # FRED blocks bursts
    raw["fetchedAt"] = date.today().isoformat()
    return raw


def _get_raw():
    try:
        raw = _fetch_raw()
        try:
            with open(CACHE_PATH, "w") as f:
                json.dump(raw, f)
        except OSError as e:
            print(f"  ⚠ could not write foreign ownership cache: {e}")
        return raw, False
    except Exception as e:
        try:
            with open(CACHE_PATH) as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            raise e
        print(f"  ⚠ live foreign ownership failed ({e}) — using cache from {raw['fetchedAt']}")
        return raw, True


def _flow_scale(level, flow, reval):
    """1 if transactions are quarterly amounts, 0.25 if they are at an annual rate."""
    ds = sorted(d for d in level if d in flow and d in reval)
    ratios = []
    for a, b in zip(ds, ds[1:]):
        if int(b[:4]) < 2000 or abs(flow[b]) < 1000:
            continue
        ratios.append((level[b] - level[a] - reval[b]) / flow[b])
    if len(ratios) < 8:
        return 1.0, None
    r = statistics.median(ratios)
    return (0.25 if abs(r - 0.25) < abs(r - 1) else 1.0), round(r, 2)


def compute(f):
    level, flow, reval = f[ROW_LEVEL], f[ROW_FLOW], f[ROW_REVAL]
    total, us_foreign = f[ALL_LEVEL], f[US_HOLD_FOREIGN]
    scale, ratio = _flow_scale(level, flow, reval)
    rows = []
    prev = None
    for d in sorted(level):
        if int(d[:4]) < START_YEAR or d not in total or d not in us_foreign:
            continue
        us_issued = total[d] - us_foreign[d]
        row = {"date": _quarter_end_month(d), "holdingsBn": round(level[d] / 1000, 1),
               "usIssuedBn": round(us_issued / 1000), "sharePct": round(100 * level[d] / us_issued, 2)}
        if prev is not None and d in flow and d in reval:
            nb = flow[d] * scale / 1000
            rv = reval[d] / 1000
            row.update({"netBuyBn": round(nb, 1), "priceBn": round(rv, 1),
                        "otherBn": round((level[d] - level[prev]) / 1000 - nb - rv, 1)})
        rows.append(row)
        prev = d

    # cumulative split of the change in holdings since each start year (for the page's range buttons)
    def split(since):
        q = [r for r in rows if r["date"] > f"{since - 1}-12" and "netBuyBn" in r]
        if not q:
            return None
        base = next((r for r in reversed(rows) if r["date"] <= f"{since - 1}-12"), rows[0])
        nb = sum(r["netBuyBn"] for r in q)
        pr = sum(r["priceBn"] for r in q)
        ot = sum(r["otherBn"] for r in q)
        return {"from": base["date"], "startBn": base["holdingsBn"], "endBn": rows[-1]["holdingsBn"],
                "netBuyBn": round(nb), "priceBn": round(pr), "otherBn": round(ot),
                "startSharePct": base["sharePct"], "endSharePct": rows[-1]["sharePct"]}

    last_year = int(rows[-1]["date"][:4])
    splits = {str(y): split(y) for y in (1990, 2000, 2010, 2020, last_year - 4, last_year - 1, last_year)
              if y <= last_year}

    # calendar-year net purchases (bar chart), partial last year flagged
    years = {}
    for r in rows:
        if "netBuyBn" in r:
            y = years.setdefault(r["date"][:4], {"year": int(r["date"][:4]), "netBuyBn": 0.0, "priceBn": 0.0, "quarters": 0})
            y["netBuyBn"] = round(y["netBuyBn"] + r["netBuyBn"], 1)
            y["priceBn"] = round(y["priceBn"] + r["priceBn"], 1)
            y["quarters"] += 1
    return rows, splits, sorted(years.values(), key=lambda y: y["year"]), scale, ratio


def calc_foreign_ownership():
    raw, stale = _get_raw()
    rows, splits, years, scale, ratio = compute(raw["fred"])
    peak = max(rows, key=lambda r: r["sharePct"])
    return {
        "asOf": raw["fetchedAt"], "stale": stale, "lastQuarter": rows[-1]["date"],
        "quarters": rows, "splits": splits, "years": years,
        "peakShare": {"date": peak["date"], "sharePct": peak["sharePct"]},
        "flowScale": scale, "flowCheckRatio": ratio,
        "note": NOTE,
    }


if __name__ == "__main__":
    o = calc_foreign_ownership()
    print("last", o["lastQuarter"], o["quarters"][-1], "scale", o["flowScale"], o["flowCheckRatio"])
    for k, v in o["splits"].items():
        print(k, v)
