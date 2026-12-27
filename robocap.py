"""
robocap.py – "Robocap" tab: RoboCap UCITS Fund, USD Institutional Founder
class (IE00BYZB6R47, launched 4.1.2016 at NAV 100), in USD, net of fees.

Fund line = the longest daily history available for free, the flyer elsewhere:
  1. 4.1.2016 – 30.6.2016: month-ends only, from the flyer's monthly table
     (no daily NAV of any class found).
  2. 14.7.2016 – 31.12.2018: flyer month-ends, with the DAILY SHAPE of the GBP
     Institutional Founder class (SHAPE_TICKER) in between. Yahoo has the USD
     class only from 2.1.2019, but the GBP class from 14.7.2016; it is
     currency-hedged (its monthly returns are within 0.22 pt of the USD
     class over these months), so it moves like the USD class day by day. Each
     month is rescaled so that both month-ends equal the flyer exactly; the
     small monthly gap (hedge carry) is spread evenly over the month.
  3. From 2.1.2019: the class's own daily NAV (FUND_TICKER, Yahoo /
     Morningstar), used as is: the flyer's returns chained from 100 land on it
     (142.96 at the end of 2018 -> 150.59 on 31.1.2019, both sources).
Monthly returns: flyer to Dec 2018, NAV from Jan 2019; later flyer months are
only a cross-check (`flyerCheck`). No update needed when a new flyer comes out.

Benchmarks: the flyer names none, these are our choice: MSCI ACWI NR USD
(MSCI endpoint, see country_returns.py; levels only stored rebased to 100),
Nasdaq 100 (QQQ) and ROBO Global Robotics & Automation (ROBO), both US ETFs,
total return after fund fees (Yahoo adjusted closes).

MANUAL_NAV: latest NAVs typed in from baha.com while Yahoo is late.

Cache robocap_cache.json (git-ignored), stale: true on fallback.
"""

import json
import os
from datetime import date

import requests

from country_returns import MSCI_URL, MSCI_HEADERS
from impactfull import _level_at, _stats, _ym_end_dates

FUND_NAME = "RoboCap UCITS Fund – USD Institutional Founder"
FUND_ISIN = "IE00BYZB6R47"
FUND_TICKER = "0P00016V8C"            # Yahoo (Morningstar) NAV, USD Founder
SHAPE_TICKER = "0P00016V8A.L"         # GBP Founder (hedged), daily from 14.7.2016
FUND_LAUNCH = "2016-01-04"            # NAV 100
# (key, short label, full name, source, code); the first one is required.
BENCHMARKS = [
    ("acwi", "ACWI", "MSCI ACWI NR USD", "msci", "892400"),
    ("ndx", "Nasdaq 100", "Nasdaq 100 (QQQ)", "yahoo", "QQQ"),
    ("robo", "ROBO ETF", "ROBO Global Robotics & Automation (ROBO)", "yahoo", "ROBO"),
]
FLYER_LABEL = "Robocap UCITS newsletter, November 2026 (data as of 30.11.2026)"
FLYER_DATE = "2026-11-30"

# Net monthly returns in USD (%), Jan..Dec, from the flyer's table.
FLYER_MONTHLY = {
    2016: [-2.42, 1.28, 4.95, -0.55, 3.36, -1.97, 3.83, 0.43, 4.36, -2.02, 0.98, 1.15],
    2017: [6.92, 1.66, 4.53, 3.99, 5.69, -1.29, 4.48, 3.02, 5.32, 6.96, 1.04, -0.82],
    2018: [7.52, -3.45, -3.66, -2.68, 1.97, -0.54, 1.17, 3.62, -1.07, -11.84, 2.12, -9.02],
    2019: [5.34, 6.98, 1.81, 4.73, -8.92, 5.54, -3.42, -5.04, 2.82, 1.28, 6.83, 1.81],
    2020: [1.30, -6.63, -9.93, 14.63, 10.64, 4.12, 5.05, 4.57, -0.48, 0.74, 11.69, 6.45],
    2021: [1.39, 0.78, -0.42, 3.94, -0.74, 6.07, 0.47, 2.71, -4.01, 8.70, -1.92, 0.76],
    2022: [-14.11, -3.48, 2.85, -12.20, -2.07, -10.23, 11.11, -5.17, -10.08, 5.38, 2.55, -5.94],
    2023: [9.21, 1.68, 5.83, -4.75, 11.72, 3.23, 2.30, -2.87, -3.65, -3.51, 16.58, 6.75],
    2024: [3.30, 6.60, 0.70, -4.07, 2.62, 4.75, -5.65, 1.76, -0.10, 1.21, 4.13, -2.95],
    2025: [2.24, -5.88, -7.48, 3.22, 9.64, 7.35, 2.54, -1.57, 1.43, 5.79, -5.80, 0.32],
    2026: [2.37, 0.58, -5.92, 18.28, 21.66, 4.55, -12.05, 2.50, 6.69, -9.41, -8.17],
}
# Cumulative returns printed on the flyer, to FLYER_DATE: (label, start month-end, %)
FLYER_PERIODS = [
    ("3 months", "2026-08", -11.25), ("YTD", "2025-12", 16.61), ("1 year", "2025-11", 16.99),
    ("3 years", "2023-11", 54.61), ("5 years", "2021-11", 37.25), ("7 years", "2019-11", 142.28),
    ("10 years", "2016-11", 262.74), ("Since launch", None, 308.19),
]

# NAVs entered by hand from baha.com when Yahoo is late. Used only for dates AFTER
# Yahoo's last NAV, so Yahoo replaces them by itself; old entries are harmless.
MANUAL_NAV = {
    "2026-12-18": 430.6255,   # = 434.5652 - 3.9397, the daily change shown on baha
    "2026-12-21": 434.5652,
}

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robocap_cache.json")

NOTE = (
    "Fund: USD Institutional Founder class (IE00BYZB6R47), net of fees. From 2.1.2019 its own daily NAV (Yahoo / "
    "Morningstar). Before that, monthly returns from the flyer; between those month-ends the daily path from "
    "14.7.2016 is an estimate: the currency-hedged GBP Founder class of the same fund, rescaled every "
    "month so that each month-end equals the flyer. January to June 2016: month-ends only. "
    "The flyer names no benchmark; the three shown are our choice. MSCI ACWI: net total return in USD (MSCI; levels "
    "not redistributed, rebased to 100). Nasdaq 100 and ROBO: US ETFs, dividends reinvested, after their own fees. "
    "Statistics use full calendar months and no risk-free rate. "
    "Marketing document data, not audited. Past performance is not a guide to future returns."
)


def _fetch_msci(code):
    url = MSCI_URL.format(cur="USD", start="20151231", end=date.today().strftime("%Y%m%d"),
                          freq="DAILY", code=code)
    r = requests.get(url, headers=MSCI_HEADERS, timeout=40)
    r.raise_for_status()
    lv = (r.json().get("indexes") or {}).get("INDEX_LEVELS") or []
    if len(lv) < 1000:
        raise ValueError(f"MSCI {code} USD: only {len(lv)} levels")
    rows = sorted((str(x["calc_date"]), float(x["level_eod"])) for x in lv)
    return [(f"{s[:4]}-{s[4:6]}-{s[6:]}", v) for s, v in rows]


def _fetch_yahoo(ticker, min_points=1000):
    import yfinance as yf
    h = yf.Ticker(ticker).history(start="2015-12-28", auto_adjust=True)
    out = [] if h.empty else [(i.strftime("%Y-%m-%d"), float(v)) for i, v in h["Close"].dropna().items()]
    if len(out) < min_points:
        raise ValueError(f"{ticker}: only {len(out)} closes")
    return out


def _fund_line(nav, shape, month_ends):
    """[(date, level)], monthly rows, first daily date. Levels are in NAV terms (launch = 100).

    nav: USD class NAV; shape: GBP class NAV (may be empty -> month-ends only);
    month_ends: {ym: (date, _)} used for the months without any daily NAV."""
    first_nav_month = nav[0][0][:7]
    shape_m = _ym_end_dates(shape)
    line, monthly = [(FUND_LAUNCH, 100.0)], []
    level = 100.0
    for y in sorted(FLYER_MONTHLY):
        for m, r in enumerate(FLYER_MONTHLY[y], start=1):
            ym = f"{y}-{m:02d}"
            if ym >= first_nav_month:
                break
            start, level = level, level * (1 + r / 100)
            monthly.append({"ym": ym, "fund": r, "src": "flyer"})
            pts = [(d, v) for d, v in shape if d[:7] == ym]
            if not pts:
                line.append((month_ends[ym][0], level))
                continue
            prev = f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"
            end_v = pts[-1][1]
            if prev not in shape_m:           # first, partial month: tie its end only
                line += [(d, level * v / end_v) for d, v in pts]
                continue
            v0 = shape_m[prev][1]
            corr = (level / start) / (end_v / v0)
            line += [(d, start * v / v0 * corr ** ((k + 1) / len(pts))) for k, (d, v) in enumerate(pts)]
    line += nav
    prev = level
    for ym, (_, v) in sorted(_ym_end_dates(nav).items()):
        monthly.append({"ym": ym, "fund": round((v / prev - 1) * 100, 2), "src": "nav"})
        prev = v
    return line, monthly


def _years_back(iso, n):
    y = int(iso[:4]) - n
    return f"{y}-02-28" if iso[5:] == "02-29" else f"{y}{iso[4:]}"


def _max_dd(vals):
    peak, worst = vals[0], 0.0
    for v in vals:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return round(worst * 100, 2)


def _build(benches, nav, shape, today):
    main_key = BENCHMARKS[0][0]
    line, monthly = _fund_line(nav, shape, _ym_end_dates(benches[main_key]))
    dates = [d for d, _ in line]
    fund = [round(v, 3) for _, v in line]
    last = dates[-1]
    for row in monthly:
        row["partial"] = row["ym"] >= today.strftime("%Y-%m")
    n_full = sum(1 for r in monthly if not r["partial"])

    def idx(d):
        return max((k for k, x in enumerate(dates) if x <= d), default=0)

    starts = {"mtd": max(d for d in dates if d[:7] < last[:7]),
              "ytd": max(d for d in dates if d[:4] < last[:4])}
    starts.update({f"{n}y": _years_back(last, n) for n in (1, 3, 5, 7, 10)})
    starts["si"] = FUND_LAUNCH

    def versus(levels):
        base = _level_at(levels, FUND_LAUNCH)
        series = [round(_level_at(levels, d) / base * 100, 3) for d in dates]
        ends = {d[:7]: v for d, v in zip(dates, series)}
        prev, mret = 100.0, []
        for row in monthly:
            mret.append(round((ends[row["ym"]] / prev - 1) * 100, 2))
            prev = ends[row["ym"]]
        periods = {}
        for key, d in starts.items():
            i = idx(d)
            f, b = fund[-1] / fund[i], series[-1] / series[i]
            p = {"fund": round((f - 1) * 100, 2), "bench": round((b - 1) * 100, 2), "from": dates[i]}
            if key not in ("mtd", "ytd", "1y"):
                yrs = (date.fromisoformat(last) - date.fromisoformat(dates[i])).days / 365.25
                p["fundAnn"] = round((f ** (1 / yrs) - 1) * 100, 2)
                p["benchAnn"] = round((b ** (1 / yrs) - 1) * 100, 2)
            periods[key] = p
        fm, bm = [r["fund"] for r in monthly[:n_full]], mret[:n_full]
        stats = {}
        for key, n in (("si", n_full), ("5y", 60), ("3y", 36)):
            s = _stats(fm[-n:], bm[-n:])
            # daily drawdown over the same months
            i0 = idx(FUND_LAUNCH if key == "si" else
                     max(d for d in dates if d[:7] <= monthly[n_full - n - 1]["ym"]))
            i1 = max(k for k, d in enumerate(dates) if d[:7] <= monthly[n_full - 1]["ym"]) + 1
            s["ddDaily"], s["benchDdDaily"] = _max_dd(fund[i0:i1]), _max_dd(series[i0:i1])
            stats[key] = s
        return {"bench": series, "monthly": mret, "stats": stats, "periods": periods, "asOf": levels[-1][0]}

    benchmarks = [dict(versus(benches[key]), key=key, short=short, name=name)
                  for key, short, name, _, _ in BENCHMARKS if key in benches]

    # flyer cross-check: monthly returns since the NAV starts, and printed periods
    nav_ret = {r["ym"]: r["fund"] for r in monthly if r["src"] == "nav" and not r["partial"]}
    gaps = [(round(nav_ret[ym] - r, 2), ym) for y, rs in FLYER_MONTHLY.items()
            for m, r in enumerate(rs, start=1) for ym in [f"{y}-{m:02d}"] if ym in nav_ret]
    worst = max(gaps, key=lambda g: abs(g[0]))
    ends = _ym_end_dates(line)
    v1 = ends[FLYER_DATE[:7]][1]
    check = [{"label": lb, "flyer": fs,
              "ours": round((v1 / (ends[ym][1] if ym else 100.0) - 1) * 100, 2)}
             for lb, ym, fs in FLYER_PERIODS]

    return {
        "asOf": last, "fundName": FUND_NAME, "isin": FUND_ISIN, "launch": FUND_LAUNCH,
        "flyer": FLYER_LABEL, "flyerDate": FLYER_DATE,
        "nav": {"date": nav[-1][0], "value": round(nav[-1][1], 2)},
        "navFrom": nav[0][0], "dailyFrom": (shape or nav)[0][0], "shapeOk": bool(shape),
        "flyerCheck": {"months": len(gaps), "maxGap": worst[0], "maxGapYm": worst[1], "periods": check},
        "dates": dates, "fund": fund, "monthly": monthly, "benchmarks": benchmarks, "note": NOTE,
    }


def calc_robocap(today=None):
    today = today or date.today()
    try:
        nav = _fetch_yahoo(FUND_TICKER)
        manual = [(d, v) for d, v in sorted(MANUAL_NAV.items()) if d > nav[-1][0]]
        nav += manual
        benches = {}
        for key, short, _, src, code in BENCHMARKS:
            try:
                benches[key] = _fetch_msci(code) if src == "msci" else _fetch_yahoo(code)
            except Exception as e:
                if key == BENCHMARKS[0][0]:
                    raise
                print(f"  ⚠ Robocap benchmark {short} ({code}) failed: {e} — skipped")
        try:
            shape = [p for p in _fetch_yahoo(SHAPE_TICKER) if p[0] < nav[0][0]]
        except Exception as e:
            print(f"  ⚠ Robocap GBP class ({SHAPE_TICKER}) failed: {e} — month-ends only before {nav[0][0]}")
            shape = []
        out = _build(benches, nav, shape, today)
        out["manualNav"] = [d for d, _ in manual]
        with open(CACHE_PATH, "w") as f:
            json.dump(out, f)
        return out
    except Exception as e:
        print(f"  ⚠ Robocap live fetch failed: {e}")
        with open(CACHE_PATH) as f:
            out = json.load(f)
        out["stale"] = True
        return out


if __name__ == "__main__":
    o = calc_robocap()
    print(o["asOf"], o["nav"], len(o["dates"]), "points, daily from", o["dailyFrom"], "check:", o["flyerCheck"])
    for b in o["benchmarks"]:
        print(b["short"], b["asOf"], b["periods"], b["stats"]["si"])
    print(o["monthly"][-3:])
