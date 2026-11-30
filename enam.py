"""
enam.py – "Enam India" tab: two Enam Asset Management India funds, each
against the benchmark its manager uses, in USD (the share-class currency).

  iof  Enam India Opportunities Fund – Class B USD (IE000JOF0403), Irish
       UCITS ICAV, class launched 14.7.2023 at NAV 10.00, vs MSCI India (USD).
       Source: "Enam IOF Class B – Factsheet – Oct 2026" (data as of
       31.10.2026): NAV 12.4408 and the period returns table (1M..SI; 2Y and
       longer read as annualised, like the SI 6.8 % which compounds to the
       chart's 124.41).
  igf  Enam India Growth Fund (Cayman) – Class A1 (KYG304271011), feeder of
       Long Term India Fund, since 20.6.2011, vs Nifty 500 (USD).
       Source: "Enam IGF Newsletter – Oct 2026": calendar-year returns
       2011–2026 YTD (they chain to 530 vs the chart's 529) and the rolling
       table (1M..S. Incp, 3 Y and longer annualised).

Fund line
  Hand-entered factsheet figures become points: year-ends from the calendar
  returns, plus the rolling-period start dates computed backwards from the
  31.10.2026 level. If Yahoo has a NAV for the ISIN (found with yf.Search at
  run time):
    - NAV from (about) the launch -> the whole line is the daily NAV and the
      factsheet points are only a cross-check;
    - NAV covering the factsheet date only -> factsheet points to 31.10.2026,
      daily NAV chained on after it;
    - no NAV -> factsheet points only (the line stops on 31.10.2026).
Benchmarks (always live, daily)
  MSCI India NR USD: MSCI getLevelDataForGraph, code 935600 ("9" + ISO 356 +
  "00", same scheme as country_returns.py; user's OK for MSCI from
  2026-10-31). Nifty 500 USD: Yahoo ^CRSLDX (price index, INR) / INR=X
  (Yahoo FX; the newsletter uses the RBI reference rate). Levels rebased to
  100, never stored raw. A failed benchmark falls back to the factsheet's
  own benchmark figures on the same points.
  `check` lists factsheet vs computed figures for every period, fund and
  benchmark, so a wrong assumption (net vs price index, annualised or not)
  shows on the page.

Each new factsheet: replace the FUNDS entry's figures and as-of date.
Cache enam_cache.json (git-ignored), stale: true on fallback.
"""

import json
import math
import os
from datetime import date, datetime, timedelta

import requests

from country_returns import MSCI_URL, MSCI_HEADERS
from impactfull import _stats

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "enam_cache.json")

# Rolling periods: (label, months back, annualised?)
PERIODS = {"1M": (1, False), "3M": (3, False), "6M": (6, False), "1Y": (12, False),
           "2Y": (24, True), "3Y": (36, True), "5Y": (60, True), "7Y": (84, True), "10Y": (120, True)}

FUNDS = [
    {
        "key": "iof",
        "name": "Enam India Opportunities Fund – Class B USD",
        "short": "EIOF B USD",
        "isin": "IE000JOF0403",
        "structure": "Irish UCITS ICAV (Article 8), daily dealing, TER 1.15 %",
        "inception": "2023-07-14",
        "asOf": "2026-10-31",
        "navAsOf": 12.4408,
        "source": "Enam IOF Class B factsheet, data as of 31.10.2026",
        "bench": {"kind": "msci", "code": "935600", "name": "MSCI India NR USD", "short": "MSCI India"},
        "annual": {},
        # label: (fund %, benchmark %)
        "periods": {"1M": (-1.8, 1.2), "3M": (-3.1, -6.2), "6M": (5.5, -4.3), "YTD": (1.7, -14.6),
                    "1Y": (1.6, -14.4), "2Y": (-0.8, -7.8), "3Y": (6.7, 4.0), "SI": (6.8, 2.8)},
        "manager": None,
    },
    {
        "key": "igf",
        "name": "Enam India Growth Fund (Cayman) – Class A1",
        "short": "EIGF A1",
        "isin": "KYG304271011",
        "structure": "Cayman feeder of Long Term India Fund, daily subs / redemptions (3 days notice), "
                     "1 % management + 20 % performance fee",
        "inception": "2011-06-20",
        "asOf": "2026-10-31",
        "navAsOf": None,
        "source": "Enam IGF newsletter, October 2026 (performance to 31.10.2026)",
        "bench": {"kind": "nifty500usd", "name": "Nifty 500 USD", "short": "Nifty 500"},
        # calendar-year returns (fund %, benchmark %); 2011 from 20.6.2011, 2026 to 31.10.2026
        "annual": {2011: (-23.5, -28.5), 2012: (34.1, 27.8), 2013: (3.0, -8.3), 2014: (46.2, 35.0),
                   2015: (7.2, -5.3), 2016: (7.4, 1.2), 2017: (68.8, 44.7), 2018: (-20.3, -11.3),
                   2019: (-1.8, 5.1), 2020: (26.7, 13.8), 2021: (40.5, 28.0), 2022: (-3.6, -7.5),
                   2023: (27.5, 25.3), 2024: (8.6, 11.8), 2025: (-3.8, 1.6), 2026: (-1.3, -13.4)},
        "periods": {"1M": (-2.0, 0.0), "3M": (-4.0, -6.6), "6M": (2.5, -3.5), "1Y": (-0.7, -14.0),
                    "3Y": (3.9, 4.4), "5Y": (4.7, 2.6), "7Y": (13.0, 7.7), "10Y": (9.5, 7.4), "SI": (11.4, 5.9)},
        # manager's own monthly-data statistics since inception (rf 4.083 %)
        "manager": [("Annualised return", "11.4 %", "5.9 %"), ("Annualised volatility", "22.0 %", "21.6 %"),
                    ("Beta", "0.93", ""), ("Jensen's alpha", "5.6 %", ""), ("R squared", "0.84", ""),
                    ("Sharpe ratio", "0.33", "0.09"), ("Information ratio", "0.61", ""),
                    ("Months of excess return", "57.3 %", "")],
    },
]

NOTE = ("Fund figures: the manager's factsheet / newsletter (hand-entered, net of fees, USD); daily NAV from "
        "Yahoo / Morningstar where available. Benchmarks: MSCI India net total return USD (MSCI, levels not "
        "redistributed, rebased to 100) and Nifty 500 in USD = Yahoo ^CRSLDX (price index) / INR=X. "
        "Points between factsheet dates are straight lines; drawdowns on those parts are point-to-point only. "
        "Marketing-document data, not audited. Past performance is not a guide to future returns.")


# ── helpers ─────────────────────────────────────────────────────────────────
def _months_back(d, n):
    """Calendar month-end n months before month-end d (YYYY-MM-DD)."""
    y, m = int(d[:4]), int(d[5:7]) - n
    while m <= 0:
        m += 12
        y -= 1
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


def _level_at(series, d):
    """Last value on or before d in [(date, value)] (sorted)."""
    v = None
    for sd, sv in series:
        if sd > d:
            break
        v = sv
    return v


def _factsheet_points(f, which):
    """[(date, level)] from the factsheet; which = 0 fund, 1 benchmark. Start = 100."""
    pts = {f["inception"]: 100.0}
    if f["annual"]:
        g = 100.0
        for y in sorted(f["annual"]):
            g *= 1 + f["annual"][y][which] / 100
            pts[f["asOf"] if y == int(f["asOf"][:4]) else f"{y}-12-31"] = g
        end = g
    else:
        si = f["periods"]["SI"][which] / 100
        yrs = (datetime.fromisoformat(f["asOf"]) - datetime.fromisoformat(f["inception"])).days / 365.25
        end = 100 * (1 + si) ** yrs
        if which == 0 and f["navAsOf"]:
            end = f["navAsOf"] * 10          # launched at 10.00 -> 100
        pts[f["asOf"]] = end
    for lab, (r_f, r_b) in f["periods"].items():
        r = (r_f, r_b)[which] / 100
        if lab == "YTD":
            d, n = f"{int(f['asOf'][:4]) - 1}-12-31", None
        elif lab in PERIODS:
            n, ann = PERIODS[lab]
            d = _months_back(f["asOf"], n)
        else:
            continue
        if d <= f["inception"] or (f["annual"] and d in pts):
            continue                          # year-ends already come from the calendar table
        growth = (1 + r) ** (n / 12) if (n and PERIODS[lab][1]) else 1 + r
        pts[d] = end / growth
    return sorted(pts.items())


def _fetch_msci(code, start):
    url = MSCI_URL.format(cur="USD", start=start.replace("-", ""), end=date.today().strftime("%Y%m%d"),
                          freq="DAILY", code=code)
    r = requests.get(url, headers=MSCI_HEADERS, timeout=40)
    r.raise_for_status()
    lv = (r.json().get("indexes") or {}).get("INDEX_LEVELS") or []
    if len(lv) < 200:
        raise ValueError(f"MSCI {code}: only {len(lv)} levels")
    out = []
    for x in sorted(lv, key=lambda x: x["calc_date"]):
        s = str(x["calc_date"])
        out.append((f"{s[:4]}-{s[4:6]}-{s[6:]}", float(x["level_eod"])))
    return out


def _yahoo_close(ticker, start):
    import yfinance as yf
    h = yf.Ticker(ticker).history(start=start, auto_adjust=True)
    return [(i.strftime("%Y-%m-%d"), float(v)) for i, v in h["Close"].dropna().items()]


def _fetch_nifty500_usd(start):
    idx = _yahoo_close("^CRSLDX", start)
    fx = dict(_yahoo_close("INR=X", start))
    if len(idx) < 200 or len(fx) < 200:
        raise ValueError(f"Nifty 500 USD: {len(idx)} index / {len(fx)} FX points")
    out, last_fx = [], None
    fx_dates = sorted(fx)
    j = 0
    for d, v in idx:
        while j < len(fx_dates) and fx_dates[j] <= d:
            last_fx = fx[fx_dates[j]]
            j += 1
        if last_fx:
            out.append((d, v / last_fx))
    return out


def _find_nav(isin):
    """(ticker, [(date, NAV)]) from Yahoo for this ISIN, or (None, [])."""
    import yfinance as yf
    try:
        quotes = yf.Search(isin, max_results=5).quotes
    except Exception as e:
        print(f"  ⚠ Yahoo search {isin}: {e}")
        return None, []
    best = (None, [])
    for q in quotes:
        try:
            s = _yahoo_close(q["symbol"], "2000-01-01")
        except Exception:
            continue
        if len(s) > len(best[1]):
            best = (q["symbol"], s)
    return best


# ── build one fund ──────────────────────────────────────────────────────────
def _build(f, bench, nav, today):
    fs_fund = _factsheet_points(f, 0)
    fs_bench = _factsheet_points(f, 1)
    mode = "factsheet"
    if nav and nav[0][0] <= (datetime.fromisoformat(f["inception"]) + timedelta(days=15)).date().isoformat():
        mode = "nav"
        b0 = nav[0][1]
        series = [(d, v / b0 * 100) for d, v in nav]
    elif nav and nav[0][0] <= f["asOf"] < nav[-1][0]:
        mode = "factsheet+nav"
        base = _level_at(nav, f["asOf"])
        end = fs_fund[-1][1]
        series = fs_fund + [(d, end * v / base) for d, v in nav if d > f["asOf"]]
    else:
        series = list(fs_fund)
    dates = [d for d, _ in series]
    fund = [v for _, v in series]

    if bench:
        b_base = _level_at(bench, f["inception"]) or bench[0][1]
        bvals = [(_level_at(bench, d) or b_base) / b_base * 100 for d in dates]
        bench_src = "live"
    else:
        fb = dict(fs_bench)
        if any(d not in fb for d in dates):
            raise ValueError("no live benchmark and dates beyond the factsheet")
        bvals = [fb[d] for d in dates]
        bench_src = "factsheet"

    last = dates[-1]

    def period(start):
        i = max((k for k, d in enumerate(dates) if d <= start), default=0)
        return {"fund": round((fund[-1] / fund[i] - 1) * 100, 2),
                "bench": round((bvals[-1] / bvals[i] - 1) * 100, 2), "from": dates[i]}

    def ann(p):
        yrs = (datetime.fromisoformat(last) - datetime.fromisoformat(p["from"])).days / 365.25
        if yrs < 1:
            return p
        p["fundAnn"] = round(((1 + p["fund"] / 100) ** (1 / yrs) - 1) * 100, 2)
        p["benchAnn"] = round(((1 + p["bench"] / 100) ** (1 / yrs) - 1) * 100, 2)
        return p

    def years_back(n):
        d = f"{int(last[:4]) - n}{last[4:]}"
        return d if d[5:] != "02-29" else d[:8] + "28"

    periods = {
        "ytd": period(f"{int(last[:4]) - 1}-12-31"),
        "1y": period(years_back(1)),
        "3y": ann(period(years_back(3))),
        "si": ann(period(dates[0])),
    }

    # calendar years where both ends exist (year-end point within 5 days, or the launch)
    def point_near(d, tol=5):
        """Last point on or before d (within tol days), else the first one after it."""
        before = [k for k, x in enumerate(dates) if x <= d
                  and (datetime.fromisoformat(d) - datetime.fromisoformat(x)).days <= tol]
        if before:
            return before[-1]
        after = [k for k, x in enumerate(dates) if x > d
                 and (datetime.fromisoformat(x) - datetime.fromisoformat(d)).days <= tol]
        return after[0] if after else None

    yearly = []
    for y in range(int(dates[0][:4]), int(last[:4]) + 1):
        i0 = 0 if y == int(dates[0][:4]) else point_near(f"{y - 1}-12-31")
        i1 = len(dates) - 1 if y == int(last[:4]) else point_near(f"{y}-12-31")
        if i0 is None or i1 is None or i1 <= i0:
            continue
        yearly.append({"year": y, "fund": round((fund[i1] / fund[i0] - 1) * 100, 2),
                       "bench": round((bvals[i1] / bvals[i0] - 1) * 100, 2),
                       "partial": y == int(last[:4]) or y == int(dates[0][:4]),
                       "from": dates[i0], "to": dates[i1],
                       "fs": f["annual"].get(y) if f["annual"] else None})

    # factsheet vs computed, on the factsheet's own dates
    check = []
    fsf, fsb = dict(fs_fund), dict(fs_bench)
    for lab, (r_f, r_b) in f["periods"].items():
        if lab == "YTD":
            d0, n, an = f"{int(f['asOf'][:4]) - 1}-12-31", None, False
        elif lab == "SI":
            d0, n, an = f["inception"], None, True
        else:
            n, an = PERIODS[lab]
            d0 = _months_back(f["asOf"], n)
        if d0 < dates[0]:
            continue

        def ret(series_pairs):
            a, b = _level_at(series_pairs, d0), _level_at(series_pairs, f["asOf"])
            if not a or not b:
                return None
            g = b / a
            if an:
                yrs = n / 12 if n else (datetime.fromisoformat(f["asOf"]) - datetime.fromisoformat(d0)).days / 365.25
                g = g ** (1 / yrs)
            return round((g - 1) * 100, 1)

        check.append({"label": lab, "ann": an, "fsFund": r_f, "fsBench": r_b,
                      "fund": ret(list(zip(dates, fund))) if mode == "nav" else None,
                      "bench": ret(bench) if bench else None})

    # monthly statistics only when the line is the daily NAV from launch
    stats = None
    if mode == "nav":
        ends = {}
        for d, fv, bv in zip(dates, fund, bvals):
            ends[d[:7]] = (fv, bv)
        yms = sorted(ends)[:-1] if last[:7] >= today.strftime("%Y-%m") else sorted(ends)
        fr, br = [], []
        for a, b in zip(yms, yms[1:]):
            fr.append((ends[b][0] / ends[a][0] - 1) * 100)
            br.append((ends[b][1] / ends[a][1] - 1) * 100)
        stats = {"si": _stats(fr, br), "3y": _stats(fr[-36:], br[-36:]) if len(fr) >= 36 else None}

    return {
        "key": f["key"], "name": f["name"], "short": f["short"], "isin": f["isin"],
        "structure": f["structure"], "inception": f["inception"], "source": f["source"],
        "factsheetAsOf": f["asOf"], "benchName": f["bench"]["name"], "benchShort": f["bench"]["short"],
        "mode": mode, "benchSource": bench_src,
        "nav": {"date": nav[-1][0], "value": round(nav[-1][1], 4)} if nav else None,
        "asOf": last, "dates": dates, "fund": [round(v, 3) for v in fund], "bench": [round(v, 3) for v in bvals],
        "periods": periods, "yearly": yearly, "check": check, "stats": stats, "manager": f["manager"],
    }


def calc_enam(today=None):
    today = today or date.today()
    try:
        out = {"funds": [], "note": NOTE}
        for f in FUNDS:
            b = f["bench"]
            try:
                bench = (_fetch_msci(b["code"], f["inception"]) if b["kind"] == "msci"
                         else _fetch_nifty500_usd(f["inception"]))
            except Exception as e:
                print(f"  ⚠ {b['name']} failed: {e} — factsheet benchmark figures used")
                bench = None
            ticker, nav = _find_nav(f["isin"])
            print(f"  {f['short']}: NAV " + (f"{ticker} from {nav[0][0]} ({len(nav)} pts)" if nav else "not on Yahoo"))
            fund = _build(f, bench, nav, today)
            fund["navTicker"] = ticker
            out["funds"].append(fund)
            for c in fund["check"]:
                print(f"    {c['label']:>4} fund {c['fsFund']:+.1f} vs {c['fund'] if c['fund'] is not None else '—'}"
                      f" · bench {c['fsBench']:+.1f} vs {c['bench'] if c['bench'] is not None else '—'}")
        out["asOf"] = max(x["asOf"] for x in out["funds"])
        with open(CACHE_PATH, "w") as fh:
            json.dump(out, fh)
        return out
    except Exception as e:
        print(f"  ⚠ Enam live build failed: {e}")
        with open(CACHE_PATH) as fh:
            out = json.load(fh)
        out["stale"] = True
        return out


if __name__ == "__main__":
    o = calc_enam()
    for f in o["funds"]:
        print(f["short"], f["mode"], f["periods"])
