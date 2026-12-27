"""
earnings_bubble.py – "Earnings bubble" monitor (Felix Zulauf's thesis, Nov 2026
interviews as relayed by the user): the risk is not a valuation bubble but
abnormally high earnings growth and margins at the AI suppliers, extrapolated
by the market, ahead of a semiconductor capacity / price cycle in 2027-28.

Three free blocks, one card on hyperscaler-capex.html (`LD.earningsBubble`):

1. Earnings growth and net margin of a basket of US-listed AI chip and
   equipment makers, from SEC EDGAR XBRL (10-Q / 10-K): TTM net income growth
   y/y and TTM net margin, for the basket, the basket ex Nvidia & Broadcom
   (Zulauf looks at tech ex the largest names), Nvidia and Micron (memory
   cycle). Fiscal quarters are mapped to calendar quarters by the month
   that holds most of the quarter (end date - 45 days). The aggregate is
   shown only for quarters where every company has reported.
2. Semiconductor cycle, FRED: PPI semiconductors (PCU334413334413), industrial
   production (IPG3344S) and capacity utilisation (CAPUTLG3344S) of NAICS 3344.
3. Market pricing: Philadelphia Semiconductor index / S&P 500 (Yahoo ^SOX,
   ^GSPC, month-end closes).

Not available free: analyst earnings revisions, forward P/E, DRAM spot
prices, TSMC / Samsung / SK Hynix (no quarterly XBRL on EDGAR).

Cache earnings_bubble_cache.json (git-ignored): the EDGAR block is re-fetched
only every CACHE_MAX_AGE_DAYS (quarterly filings), FRED / Yahoo every run;
on failure the cached block is used and `stale` is set.
"""

import json
import os
import time
from datetime import date, datetime, timedelta

import requests

from hyperscaler_capex import SEC_HEADERS
from valuation_yields import _fetch_fred_series

BASKET = [
    # (name, ticker, CIK — several when the filer changed, newest first)
    ("Nvidia",            "NVDA", "0001045810"),
    ("Broadcom",          "AVGO", "0001730168"),
    ("AMD",               "AMD",  "0000002488"),
    ("Micron",            "MU",   "0000723125"),
    ("Marvell",           "MRVL", "0001835632,0001058057"),   # re-domiciled to Delaware in 2021
    ("Applied Materials", "AMAT", "0000006951"),
    ("Lam Research",      "LRCX", "0000707549"),
    ("KLA",               "KLAC", "0000319201"),
]
EX_LARGEST = {"NVDA", "AVGO"}

REVENUE_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"]
# ProfitLoss (incl. minority interests, negligible here) only fills periods
# NetIncomeLoss lacks: Broadcom switched to it in FY2025.
NET_INCOME_TAGS = ["NetIncomeLoss", "ProfitLoss"]

FRED_SERIES = {
    "ppi": "PCU334413334413",        # PPI: semiconductor & related device mfg
    "production": "IPG3344S",        # Industrial production: semis & other electronic components
    "utilization": "CAPUTLG3344S",   # Capacity utilisation, same industry
}
CYCLE_START = "2000-01-01"
SOX_START = "1995-01-01"

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "earnings_bubble_cache.json")
CACHE_MAX_AGE_DAYS = 7
CACHE_SCHEMA_VERSION = 1

NOTE = (
    "Inspired by Felix Zulauf's \"earnings bubble\" argument (Nov 2026): valuations look reasonable only "
    "because earnings growth (~100 % y/y) and net margins (60-70 % at some chip makers) are at cyclical "
    "extremes that the market extrapolates; new chip capacity in 2028 could then push prices, margins and "
    "earnings down together with the P/E. What to watch: earnings growth slowing and margins rolling over "
    "(top), production and capacity rising while chip prices fall (middle), and the semiconductor index "
    "starting to lag the S&P 500 (bottom). Basket = {basket}; fiscal quarters mapped to calendar quarters, "
    "trailing-twelve-month sums from SEC EDGAR 10-Q / 10-K filings; growth left blank when the year-earlier "
    "TTM net income was not positive. Not covered (paid data): analyst earnings revisions, forward P/E, "
    "DRAM spot prices, TSMC / Samsung / SK Hynix. The semiconductor PPI is quality-adjusted and trends "
    "down over time, so its direction matters more than its level."
)


# ── 1. EDGAR ───────────────────────────────────────────────────────────────

def _concept(cik, tag):
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{tag}.json"
    r = requests.get(url, headers=SEC_HEADERS, timeout=30)
    time.sleep(0.15)  # stay under SEC's 10 requests/s
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return [x for x in r.json().get("units", {}).get("USD", [])
            if x.get("form") in ("10-Q", "10-K") and x.get("start")]


def _quarterly(ciks, tags):
    """{period_end: value for that ~3-month quarter}. Direct 3-month facts
    win; otherwise a cumulative fact minus the cumulative fact with the same
    start ending ~one quarter earlier (Q4 = full year - 9 months). Tags are
    in priority order: a later tag only fills (start, end) periods the
    earlier ones lack; within a tag the latest filing wins."""
    latest = {}
    for tag in tags:
        for cik in ciks.split(","):          # newest filer first
            this = {}
            for x in _concept(cik, tag):
                k = (x["start"], x["end"])
                if k not in this or x["filed"] > this[k]["filed"]:
                    this[k] = x
            for k, x in this.items():
                latest.setdefault(k, x)
    days = lambda s, e: (date.fromisoformat(e) - date.fromisoformat(s)).days
    out, by_start = {}, {}
    for (s, e), x in latest.items():
        by_start.setdefault(s, {})[e] = x["val"]
        if 80 <= days(s, e) <= 100:
            out[e] = x["val"]
    for s, ends in by_start.items():
        for e, v in ends.items():
            if e in out or days(s, e) < 150:
                continue
            prev = [p for p in ends if 80 <= days(p, e) <= 100]
            if prev:
                out[e] = v - ends[prev[0]]
    return out


def _q_end(year, month):
    """Last day of the calendar quarter ending in `month` (3, 6, 9 or 12)."""
    return date(year, month, {3: 31, 6: 30, 9: 30, 12: 31}[month])


def _cal_quarter(end):
    """Calendar quarter-end holding most of a fiscal quarter ending `end`."""
    d = date.fromisoformat(end) - timedelta(days=45)
    return _q_end(d.year, 3 * ((d.month - 1) // 3 + 1))


def _cal_quarter_shift(q, n):
    i = q.year * 4 + q.month // 3 - 1 + n
    return _q_end(i // 4, 3 * (i % 4 + 1))


def _company(name, ticker, ciks):
    rev = _quarterly(ciks, REVENUE_TAGS)
    ni = _quarterly(ciks, NET_INCOME_TAGS)
    q_rev, q_ni, q_end = {}, {}, {}
    for e in sorted(set(rev) & set(ni)):
        cq = _cal_quarter(e)
        q_rev[cq], q_ni[cq], q_end[cq] = rev[e], ni[e], e
    rows = {}
    for cq in sorted(q_rev):
        window = [_cal_quarter_shift(cq, -i) for i in range(4)]
        if all(w in q_rev for w in window):
            rows[cq] = {"periodEnd": q_end[cq],
                        "revenueTTM": sum(q_rev[w] for w in window),
                        "netIncomeTTM": sum(q_ni[w] for w in window)}
    if not rows:
        raise ValueError(f"{ticker}: no complete TTM window")
    return {"name": name, "ticker": ticker, "ttm": rows}


def _growth(now, before):
    if before is None or before <= 0:
        return None
    return round((now / before - 1) * 100, 1)


def _edgar_block():
    comps = []
    for name, ticker, cik in BASKET:
        comps.append(_company(name, ticker, cik))
        print(f"    {ticker}: {len(comps[-1]['ttm'])} TTM quarters")

    def agg(cq, members):
        if not all(cq in c["ttm"] for c in members):
            return None
        return (sum(c["ttm"][cq]["revenueTTM"] for c in members),
                sum(c["ttm"][cq]["netIncomeTTM"] for c in members))

    groups = {
        "basket": comps,
        "exLargest": [c for c in comps if c["ticker"] not in EX_LARGEST],
        "nvda": [c for c in comps if c["ticker"] == "NVDA"],
        "mu": [c for c in comps if c["ticker"] == "MU"],
    }
    all_q = sorted({q for c in comps for q in c["ttm"]})
    quarters = []
    for cq in all_q:
        row = {"quarter": cq.isoformat()}
        for key, members in groups.items():
            a, b = agg(cq, members), agg(_cal_quarter_shift(cq, -4), members)
            row[key + "Margin"] = round(a[1] / a[0] * 100, 1) if a and a[0] else None
            row[key + "Growth"] = _growth(a[1], b[1]) if a and b else None
            if key == "basket":
                row["basketNetIncomeTTM"] = a[1] if a else None
                row["basketRevenueTTM"] = a[0] if a else None
        quarters.append(row)
    while quarters and quarters[-1]["basketMargin"] is None:   # trailing quarters not all reported yet
        quarters.pop()

    companies = []
    for c in comps:
        cq = max(c["ttm"])
        cur, prev = c["ttm"][cq], c["ttm"].get(_cal_quarter_shift(cq, -4))
        companies.append({
            "name": c["name"], "ticker": c["ticker"], "quarter": cq.isoformat(),
            "periodEnd": cur["periodEnd"], "revenueTTM": cur["revenueTTM"],
            "netIncomeTTM": cur["netIncomeTTM"],
            "margin": round(cur["netIncomeTTM"] / cur["revenueTTM"] * 100, 1) if cur["revenueTTM"] else None,
            "growth": _growth(cur["netIncomeTTM"], prev["netIncomeTTM"]) if prev else None,
        })
    return {"quarters": quarters, "companies": companies,
            "fetchedAt": datetime.now().isoformat(timespec="seconds")}


# ── 2. FRED semiconductor cycle ────────────────────────────────────────────

def _yoy(series):
    pts = sorted((d, v) for d, v in series.items())
    idx = dict(pts)
    out = []
    for d, v in pts:
        dd = date.fromisoformat(d)
        prev = idx.get(date(dd.year - 1, dd.month, dd.day).isoformat())
        if prev and d >= CYCLE_START:
            out.append({"date": d, "v": round((v / prev - 1) * 100, 2)})
    return out


def _cycle_block():
    raw = {k: _fetch_fred_series(sid) for k, sid in FRED_SERIES.items()}
    return {
        "ppiYoy": _yoy(raw["ppi"]),
        "productionYoy": _yoy(raw["production"]),
        "utilization": [{"date": d, "v": round(v, 1)} for d, v in sorted(raw["utilization"].items())
                        if d >= CYCLE_START],
        "series": FRED_SERIES,
    }


# ── 3. SOX / S&P 500 ───────────────────────────────────────────────────────

def _sox_block():
    import pandas as pd
    import yfinance as yf
    px = yf.download(["^SOX", "^GSPC"], start=SOX_START, interval="1d",
                     auto_adjust=False, progress=False)["Close"].dropna()
    px.index = px.index.tz_localize(None) if px.index.tz is not None else px.index
    m = px.groupby(px.index.to_period("M")).last()
    ratio = m["^SOX"] / m["^GSPC"]
    ratio = ratio / ratio.iloc[0] * 100
    last_day = px.index[-1].date().isoformat()
    pts = [{"date": (p.to_timestamp(how="end").date().isoformat() if i < len(ratio) - 1 else last_day),
            "v": round(float(v), 2)} for i, (p, v) in enumerate(ratio.items())]
    hi = max(pts, key=lambda p: p["v"])
    return {"ratio": pts, "base": pts[0]["date"][:7], "peak": hi,
            "fromPeakPct": round((pts[-1]["v"] / hi["v"] - 1) * 100, 1)}


# ── assembly ───────────────────────────────────────────────────────────────

def _load_cache():
    try:
        with open(CACHE_PATH) as f:
            c = json.load(f)
        return c if c.get("schema") == CACHE_SCHEMA_VERSION else {}
    except (OSError, json.JSONDecodeError):
        return {}


def calc_earnings_bubble():
    cache = _load_cache()
    out, stale = {}, []

    edgar = cache.get("edgar")
    fresh = edgar and (datetime.now() - datetime.fromisoformat(edgar["fetchedAt"])).days < CACHE_MAX_AGE_DAYS
    if not fresh:
        try:
            edgar = _edgar_block()
        except Exception as e:
            print(f"  ⚠ earnings bubble EDGAR fetch failed ({e})" + (" — using cache" if edgar else ""))
            if not edgar:
                raise
            stale.append("SEC EDGAR")
    out["edgar"] = edgar

    for key, fn, label in (("cycle", _cycle_block, "FRED"), ("sox", _sox_block, "Yahoo")):
        try:
            out[key] = fn()
        except Exception as e:
            print(f"  ⚠ earnings bubble {label} fetch failed ({e})" + (" — using cache" if cache.get(key) else ""))
            out[key] = cache.get(key)
            stale.append(label)

    try:
        with open(CACHE_PATH, "w") as f:
            json.dump(dict(out, schema=CACHE_SCHEMA_VERSION), f)
    except OSError as e:
        print(f"  ⚠ could not write earnings bubble cache: {e}")

    basket = ", ".join(f"{n} ({t})" for n, t, _ in BASKET)
    return {
        "basket": [{"name": n, "ticker": t} for n, t, _ in BASKET],
        "exLargest": sorted(EX_LARGEST),
        "quarters": edgar["quarters"],
        "companies": edgar["companies"],
        "cycle": out["cycle"],
        "sox": out["sox"],
        "stale": stale,
        "note": NOTE.format(basket=basket),
    }


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    r = calc_earnings_bubble()
    for q in r["quarters"][-6:]:
        print(q)
    for c in r["companies"]:
        print(c)
    if r["cycle"]:
        print("PPI", r["cycle"]["ppiYoy"][-1], "IP", r["cycle"]["productionYoy"][-1], "CU", r["cycle"]["utilization"][-1])
    if r["sox"]:
        print("SOX/SPX", r["sox"]["ratio"][-1], "peak", r["sox"]["peak"], r["sox"]["fromPeakPct"])
    print("stale:", r["stale"])
