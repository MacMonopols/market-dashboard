"""
foreign_debt.py – Foreign holdings of US federal debt: share over time, how
much of the new debt foreigners finance, official vs private, and the main
holder countries. Set up 2026-12-08 (user's request, after the foreign
ownership of US equities card).

FRED, quarterly (Treasury Bulletin, Fiscal Service):
    FDHBFIN   federal debt held by foreign and international investors
              (units differ between FRED pages, billions vs millions: they
              are detected against FYGFDPUN)
    FYGFDPUN  federal debt held by the public ($m; includes the Fed's holdings)
FRED, weekly (H.4.1, Fed):
    WMTSECL1  marketable Treasuries held in custody at the New York Fed for
              foreign official and international accounts ($m) — a LOWER
              BOUND for official (central bank / government) holdings: not
              every central bank keeps its Treasuries there. Quarter-end =
              last Wednesday of the quarter.
Treasury TIC, monthly: "Major Foreign Holders of Treasury Securities"
    slt_table5.txt (replaced mfh.txt). Format not seen from the cloud
    session: parsed defensively (a country row = a name followed by numbers,
    latest month first); if parsing fails the country table is skipped.
    Holdings are attributed by custodian country (UK, Belgium, Luxembourg,
    Cayman hold on behalf of others), said on the page.

Cache foreign_debt_cache.json (git-ignored), stale on fallback.
"""

import json
import os
import re
import statistics
import time
from datetime import date

import requests

from valuation_yields import _fetch_fred_series, _quarter_end_month

FOREIGN = "FDHBFIN"
PUBLIC = "FYGFDPUN"
CUSTODY = "WMTSECL1"
TIC_URLS = (
    "https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table5.txt",
    "https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/mfh.txt",
)
START_YEAR = 1970
CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foreign_debt_cache.json")

NOTE = (
    "Foreign holdings = federal debt held by foreign and international investors (Treasury Bulletin, via "
    "FRED), as a share of the federal debt held by the public (which includes the Federal Reserve's "
    "holdings). Share of new debt = increase in foreign holdings / increase in debt held by the public over "
    "the period. Official custody = marketable Treasuries the New York Fed holds for foreign central banks "
    "and international accounts (H.4.1): a lower bound for official holdings, as not all of them keep "
    "their Treasuries there; foreign holdings minus custody ≈ private foreign investors plus official "
    "holdings kept elsewhere. Country table: Treasury TIC 'Major Foreign Holders', by country of the "
    "custodian — the UK, Belgium, Luxembourg, Switzerland or the Cayman Islands largely hold on behalf of "
    "investors elsewhere, so countries are approximate."
)


def _num(s):
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_tic_table(text):
    """{'months': [...], 'rows': [{'country', 'values': [...]}]} from the TIC text table, or None.
    Values are $bn, latest month first (that is how the table is laid out)."""
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    month_re = re.compile(r"\b(19|20)\d{2}[-/ ]?(0[1-9]|1[0-2])\b|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*(19|20)\d{2}\b")
    mon_only = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b")
    year_only = re.compile(r"\b(19|20)\d{2}\b")
    months, rows = None, []
    for i, l in enumerate(lines):
        found = [m.group(0) for m in month_re.finditer(l)]
        if months is None and len(found) >= 3:
            months = found
            continue
        # month names on one line, years on the next (old mfh.txt layout)
        if months is None and i + 1 < len(lines):
            mons = mon_only.findall(l)
            yrs = [m.group(0) for m in year_only.finditer(lines[i + 1])]
            if len(mons) >= 3 and len(yrs) >= len(mons) and not re.search(r"\d", l):
                months = [f"{m} {y}" for m, y in zip(mons, yrs)]
                continue
        if months is not None and not rows and re.fullmatch(r"[\s\d]+", l):
            continue                      # the years line itself
        if months is None:
            continue
        # a row = a name (no digits) followed by at least 3 numbers, any spacing / tabs
        m = re.match(r"^\s*([A-Za-z][^\d\t]*?)[\s:]+((?:-?[\d,]+(?:\.\d+)?\s*){3,})$", l)
        if not m:
            continue
        name = m.group(1).strip(" .*:")
        vals = [_num(v) for v in m.group(2).split()]
        rows.append({"country": name, "values": [v for v in vals if v is not None]})
    if not months or len(rows) < 5:
        return None
    total = next((r for r in rows if re.search(r"grand total|^total", r["country"], re.I)), None)
    official = next((r for r in rows if re.search(r"official", r["country"], re.I)), None)
    countries = [r for r in rows if r is not total and r is not official
                 and not re.search(r"total|of which|all other|foreign official|treasury bills|t-bonds", r["country"], re.I)]
    return {"months": months, "rows": countries, "total": total, "official": official}


def _fetch_tic():
    last_err = None
    for url in TIC_URLS:
        try:
            r = requests.get(url, timeout=40)
            r.raise_for_status()
            parsed = parse_tic_table(r.text)
            if parsed:
                parsed["url"] = url
                return parsed
            last_err = f"could not parse {url}"
        except Exception as e:
            last_err = f"{url}: {e}"
    raise RuntimeError(last_err)


def _fetch_raw():
    raw = {"fred": {}}
    for sid in (FOREIGN, PUBLIC, CUSTODY):
        try:
            raw["fred"][sid] = _fetch_fred_series(sid)
        except Exception as e:
            if sid == CUSTODY:            # optional
                print(f"  ⚠ {sid} failed: {e}")
                continue
            raise
        time.sleep(1)
    try:
        raw["tic"] = _fetch_tic()
    except Exception as e:
        print(f"  ⚠ TIC Major Foreign Holders not available: {e}")
        raw["tic"] = None
    raw["fetchedAt"] = date.today().isoformat()
    return raw


def _get_raw():
    try:
        raw = _fetch_raw()
        try:
            with open(CACHE_PATH, "w") as f:
                json.dump(raw, f)
        except OSError as e:
            print(f"  ⚠ could not write foreign debt cache: {e}")
        return raw, False
    except Exception as e:
        try:
            with open(CACHE_PATH) as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            raise e
        print(f"  ⚠ live foreign debt failed ({e}) — using cache from {raw['fetchedAt']}")
        return raw, True


def _quarter_key(d):
    """FRED quarterly key (first day of the quarter) for any YYYY-MM-DD."""
    m = (int(d[5:7]) - 1) // 3 * 3 + 1
    return f"{d[:4]}-{m:02d}-01"


def compute(f, tic=None):
    foreign, public = f[FOREIGN], f[PUBLIC]
    custody_w = f.get(CUSTODY) or {}
    common = [d for d in sorted(foreign) if d in public and int(d[:4]) >= START_YEAR]
    # FDHBFIN units: billions on some FRED pages, millions on others
    ratio = statistics.median(foreign[d] / public[d] for d in common[-20:])
    f_scale = 1.0 if ratio > 0.02 else 1000.0          # -> millions, like FYGFDPUN
    custody = {}
    for d in sorted(custody_w):
        custody[_quarter_key(d)] = custody_w[d]         # last Wednesday of the quarter wins

    rows = []
    for d in common:
        fb = foreign[d] * f_scale / 1000
        pb = public[d] / 1000
        row = {"date": _quarter_end_month(d), "foreignBn": round(fb, 1), "publicBn": round(pb, 1),
               "sharePct": round(100 * fb / pb, 2)}
        if d in custody:
            cb = custody[d] / 1000
            row.update({"officialBn": round(cb, 1), "officialSharePct": round(100 * cb / pb, 2),
                        "officialOfForeignPct": round(100 * cb / fb, 1)})
        rows.append(row)

    def financed(i0, i1):
        dp = rows[i1]["publicBn"] - rows[i0]["publicBn"]
        df = rows[i1]["foreignBn"] - rows[i0]["foreignBn"]
        return {"from": rows[i0]["date"], "to": rows[i1]["date"], "publicIncBn": round(dp), "foreignIncBn": round(df),
                "pct": round(100 * df / dp, 1) if dp > 0 else None}

    n = len(rows) - 1
    windows = {k: financed(max(0, n - q), n) for k, q in (("1y", 4), ("5y", 20), ("10y", 40), ("20y", 80))}
    peak = max(rows, key=lambda r: r["sharePct"])
    off = [r for r in rows if "officialBn" in r]
    peak_off = max(off, key=lambda r: r["officialBn"]) if off else None

    countries = None
    if tic:
        t = tic
        top = sorted(t["rows"], key=lambda r: -(r["values"][0] if r["values"] else 0))
        def chg(r, k):
            return round(r["values"][0] - r["values"][k], 1) if len(r["values"]) > k else None
        countries = {
            "months": t["months"][:13], "url": t.get("url"),
            "totalBn": t["total"]["values"][0] if t.get("total") else None,
            "officialBn": t["official"]["values"][0] if t.get("official") else None,
            "rows": [{"country": r["country"], "latestBn": r["values"][0], "chg12Bn": chg(r, 12),
                      "chg1Bn": chg(r, 1)} for r in top[:20]],
        }
    return rows, windows, peak, peak_off, countries, f_scale


def calc_foreign_debt():
    raw, stale = _get_raw()
    rows, windows, peak, peak_off, countries, f_scale = compute(raw["fred"], raw.get("tic"))
    return {
        "asOf": raw["fetchedAt"], "stale": stale, "lastQuarter": rows[-1]["date"],
        "quarters": rows, "windows": windows,
        "peakShare": {"date": peak["date"], "sharePct": peak["sharePct"]},
        "peakOfficial": {"date": peak_off["date"], "officialBn": peak_off["officialBn"]} if peak_off else None,
        "countries": countries, "foreignUnitScale": f_scale, "note": NOTE,
    }


if __name__ == "__main__":
    o = calc_foreign_debt()
    print(o["quarters"][-1], o["windows"], o["peakShare"], o["peakOfficial"])
    if o["countries"]:
        for r in o["countries"]["rows"][:10]:
            print(r)
