#!/usr/bin/env python3
"""
fetch_data.py  –  Lädt ALLE Marktdaten (YTD + 52W-Bandbreite) von Yahoo Finance
                  und schreibt live_data.js für das Dashboard.

Aufruf:  python3 fetch_data.py
Bedarf:  pip install yfinance
"""

import yfinance as yf
import json
import os
import csv
import io
import re
import requests
from datetime import datetime, timezone, timedelta
from hyperscaler_capex import fetch_hyperscaler_capex
from hyperscaler_funding import calc_hyperscaler_funding
from published_fallback import load_published, carry_over, us_cape_from_yields
from valuation_yields import get_valuation_raw, calc_valuation_yields, calc_expected_return, get_shiller_tr_cape
from regional_expected_return import calc_regional_expected_return
from fund_flows import calc_fund_flows

# ── Konfiguration ────────────────────────────────────────────────────────────

YTD_YEAR = 2026
YTD_START = datetime(YTD_YEAR, 1, 1, tzinfo=timezone.utc)

# FX-Paare (alle → CHF)
FX_TICKERS = {
    "USD": "USDCHF=X",
    "EUR": "EURCHF=X",
    "GBP": "GBPCHF=X",
}

# ── Local-currency view (YTD Dashboard toggle CHF / Local) ──────────────────
# Local return = CHF return with the market's own currency move taken out:
# value_local(t) = price(t) × quote→CHF(t) / local→CHF(t). Exact for an
# unhedged single-currency fund (EWJ in USD → Nikkei-like return in JPY).
# Default local currency = the ETF's quote currency. Multi-currency baskets
# (EM, ACWI, Pacific …) have no single local currency: they are shown in
# USD (or EUR) and flagged `basket` on the page — not an MSCI "local
# currency" index return, which strips each constituent's own FX.
LOCAL_CCY = {
    "Japanese Equities": "JPY",
    "UK Equities": "GBP",
    "Eurozone Equities (EURO STOXX 50)": "EUR",
    "European Real Estate (Equities)": "EUR",
    "EUR Bonds": "EUR",
    "Gold Bullion (unhedged)": "USD",        # ZGLD.SW is CHF-quoted, gold is priced in USD
    # EM countries (USD-quoted iShares ETFs)
    "Taiwan": "TWD", "China": "HKD", "Korea": "KRW", "India": "INR",
    "South Africa": "ZAR", "Brazil": "BRL", "Saudi Arabia": "SAR",
    "Mexico": "MXN", "UAE": "AED", "Indonesia": "IDR", "Thailand": "THB",
    "Malaysia": "MYR",
    # Eurozone countries
    "France": "EUR", "Germany": "EUR", "Netherlands": "EUR", "Spain": "EUR",
    "Italy": "EUR", "Finland": "EUR", "Belgium": "EUR",
}
# SPY sector weights from Yahoo (funds_data.sector_weightings, Morningstar
# sector names, close to GICS) → keys of SUB_MARKETS["S&P 500 Sectors"]
SPY_SECTOR_KEYS = {
    "technology": "Information Technology", "financial_services": "Financials",
    "communication_services": "Communication Services",
    "consumer_cyclical": "Consumer Discretionary", "healthcare": "Health Care",
    "industrials": "Industrials", "consumer_defensive": "Consumer Staples",
    "energy": "Energy", "utilities": "Utilities", "realestate": "Real Estate",
    "basic_materials": "Materials",
}


def add_spy_sector_weights(group):
    """Adds `weight` (% of SPY) to each sector entry; skipped on failure."""
    try:
        w = yf.Ticker("SPY").funds_data.sector_weightings or {}
    except Exception as e:
        print(f"  ⚠ SPY sector weights: {e}")
        return
    for k, name in SPY_SECTOR_KEYS.items():
        if k in w and name in group and "ytd" in group[name]:
            group[name]["weight"] = round(w[k] * 100, 1)
    print(f"  SPY sector weights: {sum(1 for v in group.values() if 'weight' in v)}/{len(group)}")


LOCAL_BASKETS = {
    "Emerging Market Equities", "Global Equities",
    "Global Equities Ex-US (MSCI W ex USA)", "Pacific ex Japan Equities",
    "Asian Real Estate (Equities)", "EM Bonds Local Currency",
    "European Real Estate (Equities)", "Commodities (Diversified, unhedged)",
    "Value Factor", "Small Cap", "Quality Factor",
}
NO_LOCAL_VIEW = {"USD / CHF", "EUR / CHF", "JPY / CHF"}   # FX rows stay vs CHF


# ── Hauptmärkte: (name, ticker, Währung des ETF) ─────────────────────────────
# Ticker = None → kein ETF verfügbar, Bandbreite wird nicht angezeigt
MAIN_MARKETS = [
    ("Emerging Market Equities",          "EEM",       "USD"),
    ("Japanese Equities",                 "EWJ",       "USD"),
    ("US Equities (S&P 500)",             "SPY",       "USD"),
    ("Magnificent 7",                     "MAGS",      "USD"),
    ("Global Equities",                   "ACWI",      "USD"),
    ("Global Equities Ex-US (MSCI W ex USA)", "EXUS.L", "USD"),
    ("Pacific ex Japan Equities",         "EPP",       "USD"),
    ("UK Equities",                       "EWU",       "USD"),
    ("Swiss Equities (SPI)",              "CHSPI.SW",  "CHF"),
    ("Eurozone Equities (EURO STOXX 50)", "FEZ",       "USD"),
    ("US Real Estate (Equities)",         "VNQ",       "USD"),
    ("Swiss Real Estate (Equity + Fonds)", "SRFCHA.SW", "CHF"),
    ("European Real Estate (Equities)",   "IPRP.AS",   "EUR"),
    # RWX (SPDR DJ INTERNATIONAL Real Estate) tracks ex-US real estate broadly
    # (Europe/Asia/Australia/Canada mixed) per its own index methodology, not
    # an Asia-specific index — was mislabeled until 2026-09-17. IASP.L
    # (iShares Asia Property Yield) is the genuine Asia-only fund. See CLAUDE.md.
    ("Asian Real Estate (Equities)",      "IASP.L",    "USD"),
    ("Commodities (Diversified, unhedged)", "ICOM.L",    "USD"),
    ("Gold Bullion (unhedged)",            "ZGLD.SW",   "CHF"),
    # CHF Bonds = Swiss GOVERNMENT bonds (CSBGC7.SW, 3-7yr), distinct from CHF
    # Corporate Bonds below (CHCORP.SW) — same govt-vs-corporate split already
    # used for EUR (SEGA.L govt vs IEAC.AS corp). Was wrongly CHCORP.SW too
    # until 2026-09-17 (both rows showed identical figures — see CLAUDE.md).
    ("CHF Bonds",                         "CSBGC7.SW", "CHF"),
    ("EM Bonds Local Currency",           "EMLC",      "USD"),
    # AGGH.SW is actually the EUR-Hedged share class of this fund (confirmed
    # via yfinance: longName "...EUR Hedged (Acc)", currency=EUR) — was
    # wrongly treated as already-CHF (tickerCcy "CHF" skips FX conversion),
    # silently missing the EUR/CHF layer, until 2026-09-17. AGGS.SW is the
    # genuine CHF-Hedged share class (currency=CHF, confirmed via yfinance).
    # See CLAUDE.md.
    ("Global Bonds (CHF hedged)",         "AGGS.SW",   "CHF"),
    # IBGE.L returns zero price data from Yahoo Finance ("possibly delisted")
    # — this row was silently showing a blank "no data" error until
    # 2026-09-17. SEGA.L (iShares Core € Govt Bond UCITS ETF, LSE, GBP-quoted)
    # is a live, broad all-maturity Eurozone government bond fund. See CLAUDE.md.
    ("EUR Bonds",                         "SEGA.L",    "GBP"),
    ("USD Bonds",                         "AGG",       "USD"),
    ("CHF Corporate Bonds",               "CHCORP.SW", "CHF"),
    ("USD Corporate Bonds",               "LQD",       "USD"),
    ("EUR Corporate Bonds",               "IEAC.AS",   "EUR"),
    ("Inflation Linked",                  "TIP",       "USD"),
    # 0-3yr Swiss govt bonds — shortest-duration fund available in the same
    # iShares CSBGC family, closest fit to a cash-like "money market" proxy.
    # Was CSBGC0.SW (7-15yr!) until 2026-09-17 — a long-duration government
    # bond fund mislabeled as money market, explaining its oversized 52W
    # swings for a supposedly cash-like row. See CLAUDE.md.
    ("Money Market CHF",                  "CSBGC3.SW", "CHF"),
    ("Money Market GBP",                  "CSH2.L",    "GBP"),
    ("Money Market USD",                  "BIL",       "USD"),
    ("Money Market EUR",                  "EXVM.DE",   "EUR"),
    ("USD / CHF",                         "USDCHF=X",  "CHF"),
    ("EUR / CHF",                         "EURCHF=X",  "CHF"),
    ("JPY / CHF",                         "JPYCHF=X",  "CHF"),
]

# ── Sub-market breakdowns (parent market name → list of sub-items) ───────────
SUB_MARKETS = {
    # Drill-down of "Global Equities" (ACWI) into its style/factor slices —
    # not a weight breakdown (these don't sum to the parent), same pattern
    # as "US Equities (S&P 500)" → Nasdaq 100 / Russell 2000 below. Moved
    # here from standalone MAIN_MARKETS rows 2026-09-17; Value Factor
    # (IWVL) and Small Cap (IUSN) were already tracked, Quality Factor
    # (IWQU) added alongside them — see WORLD_VALUE_TICKER /
    # WORLD_QUALITY_TICKER below for the same tickers' other use (Long
    # Term Summary's factor-vs-cap-weighted ratio charts).
    "Global Equities": [
        ("Value Factor",   "IWVL.SW", "USD"),
        ("Small Cap",      "IUSN.DE", "EUR"),
        ("Quality Factor", "IWQU.SW", "USD"),
    ],
    "Emerging Market Equities": [
        ("Taiwan",       "EWT",  "USD"),
        ("China",        "MCHI", "USD"),
        ("Korea",        "EWY",  "USD"),
        ("India",        "INDA", "USD"),
        ("South Africa", "EZA",  "USD"),
        ("Brazil",       "EWZ",  "USD"),
        ("Saudi Arabia", "KSA",  "USD"),
        ("Mexico",       "EWW",  "USD"),
        ("UAE",          "UAE",  "USD"),
        ("Indonesia",    "EIDO", "USD"),
        ("Thailand",     "THD",  "USD"),
        ("Malaysia",     "EWM",  "USD"),
    ],
    "US Equities (S&P 500)": [
        ("Nasdaq 100",   "QQQ",      "USD"),
        ("Russell 2000", "IWM",      "USD"),
    ],
    "Magnificent 7": [
        ("Apple",     "AAPL",  "USD"),
        ("Microsoft", "MSFT",  "USD"),
        ("Alphabet",  "GOOGL", "USD"),
        ("Amazon",    "AMZN",  "USD"),
        ("Nvidia",    "NVDA",  "USD"),
        ("Meta",      "META",  "USD"),
        ("Tesla",     "TSLA",  "USD"),
    ],
    "Swiss Equities (SPI)": [
        ("SMI",       "CSSMI.SW",  "CHF"),
        ("SPI Extra", "CSSMIM.SW", "CHF"),
    ],
    # Not a main row: shown as a second block in the "US Equities (S&P 500)"
    # drill-down on the YTD Dashboard (index.html, buildSectorRows()). SPDR Select Sector ETFs = the
    # 11 GICS sectors of the S&P 500, total return (auto_adjust). Weights:
    # SPY_SECTOR_KEYS below.
    "S&P 500 Sectors": [
        ("Information Technology", "XLK",  "USD"),
        ("Financials",             "XLF",  "USD"),
        ("Communication Services", "XLC",  "USD"),
        ("Consumer Discretionary", "XLY",  "USD"),
        ("Health Care",            "XLV",  "USD"),
        ("Industrials",            "XLI",  "USD"),
        ("Consumer Staples",       "XLP",  "USD"),
        ("Energy",                 "XLE",  "USD"),
        ("Utilities",              "XLU",  "USD"),
        ("Real Estate",            "XLRE", "USD"),
        ("Materials",              "XLB",  "USD"),
    ],
    "Eurozone Equities (EURO STOXX 50)": [
        ("France",      "EWQ",  "USD"),
        ("Germany",     "EWG",  "USD"),
        ("Netherlands", "EWN",  "USD"),
        ("Spain",       "EWP",  "USD"),
        ("Italy",       "EWI",  "USD"),
        ("Finland",     "EFNL", "USD"),
        ("Belgium",     "EWK",  "USD"),
    ],
}

# ── World Market Capitalisation ──────────────────────────────────────────────
# Baseline: Q2 2026 (30 June 2026) — source: Dimensional "2026 Q2" quarterly
# market review, "World Market Capitalization" figures. Index representation:
#   US Market              → Russell 3000 Index            → $72.3T (63%)
#   International Developed → MSCI World ex USA IMI Index   → $28.5T (25%)
#   Emerging Markets       → MSCI Emerging Markets IMI Idx → $14.0T (12%)
# Dollar values are updated dynamically by scaling with ETF performance since baseline.
# This avoids any web-scraping: we already download these ETFs for the main dashboard.
WORLD_MKTCAP_BASELINE = {
    "date":  "2026-06-30",
    "total": 114.8,   # USD trillions
    "regions": [
        {"name": "US Market",             "pct": 63, "trillions": 72.3, "etf": "SPY",  "ccy": "USD", "color": "#003a5c"},
        {"name": "International Developed","pct": 25, "trillions": 28.5, "etf": "EFA",  "ccy": "USD", "color": "#b8922a"},
        {"name": "Emerging Markets",       "pct": 12, "trillions": 14.0, "etf": "EEM",  "ccy": "USD", "color": "#5a7a3a"},
    ],
}
MKTCAP_BASELINE_DATE = datetime(2026, 6, 30, tzinfo=timezone.utc)

# SpaceX (SPCX) IPO lock-up unlock schedule — free float as % of total
# shares outstanding over time, used as a stable reference for SPCX's free
# float instead of yfinance's `floatShares`, which has been shown to
# undercount by ~half (the same share-class bug already found and fixed for
# `sharesOutstanding` — see fetch_live_float_cap()).
#
# Replaces the earlier fixed SPCX_IPO_FLOAT_SHARES anchor (555,555,555
# shares ≈ 4.9% at IPO pricing), which CLAUDE.md flagged as going stale once
# the 2026-08-04 lock-up expiry started legitimately releasing more shares
# into the float. This schedule models that release over time instead of
# freezing it at the IPO number.
#
# Reconstructed from a third-party infographic (Boyan Girginov, sourced to
# SpaceX's SEC prospectus filed 17 June 2026) rather than a primary filing
# read directly — dates/percentages are therefore APPROXIMATE (the source
# chart itself notes "figures approximate... eligibility to sell ≠ actual
# selling"). Flagged the same way the ACWI stockanalysis.com fallback and
# the SPY top-10 history chart are flagged elsewhere in this file — not
# presented as ground truth. Revisit if a more authoritative source turns up.
#
# Two early tranches ("accelerated early unlock" and the "normal" schedule)
# converge by ~2027-01; a slower cadence then runs until Musk's 46.1% stake
# unlocks in a single day around Day 366 of the Jun-11-2026 prospectus clock
# (~2027-06-12), followed by a short tail to 100% by ~2027-09.
SPCX_UNLOCK_SCHEDULE = [
    (datetime(2026, 6, 11, tzinfo=timezone.utc),   4.9),   # IPO pricing (ex-greenshoe ≈4.2%)
    (datetime(2026, 8,  8, tzinfo=timezone.utc),  11.8),
    (datetime(2026, 8, 20, tzinfo=timezone.utc),  15.2),
    (datetime(2026, 9,  9, tzinfo=timezone.utc),  17.7),
    (datetime(2026, 9, 24, tzinfo=timezone.utc),  20.1),
    (datetime(2026, 10, 9, tzinfo=timezone.utc),  22.6),
    (datetime(2026, 10, 24, tzinfo=timezone.utc), 25.1),
    (datetime(2026, 12, 8, tzinfo=timezone.utc),  27.6),
    (datetime(2027, 1, 1,  tzinfo=timezone.utc),  40.0),   # accelerated + normal tranches converge
    (datetime(2027, 2, 1,  tzinfo=timezone.utc),  42.7),
    (datetime(2027, 3, 1,  tzinfo=timezone.utc),  44.1),
    (datetime(2027, 4, 1,  tzinfo=timezone.utc),  46.7),
    (datetime(2027, 5, 1,  tzinfo=timezone.utc),  48.1),
    (datetime(2027, 6, 1,  tzinfo=timezone.utc),  50.8),
    (datetime(2027, 6, 12, tzinfo=timezone.utc),  96.9),   # Musk's 46.1% stake unlocks (Day 366)
    (datetime(2027, 8, 1,  tzinfo=timezone.utc),  99.5),
    (datetime(2027, 9, 1,  tzinfo=timezone.utc), 100.0),   # full unlock
]

# Anthropic (ANT): Nasdaq IPO 2026-11-19, priced at $83 (above the $70-78
# range), opened at $111.50. ~980M shares sold ($81.3bn base deal, plus a
# 30-day greenshoe of ~$12bn) out of ~13.09B shares outstanding (Yahoo's
# impliedSharesOutstanding; its plain sharesOutstanding of ~7.43B again
# counts one share class only, like SPCX) → ≈ 7.5 % free float at IPO,
# ≈ 8.6 % if the greenshoe is exercised (Motley Fool, 2026-11-19). The
# "$2tn" valuation quoted in the press is FULLY DILUTED (~18B shares incl.
# options / RSUs); this card uses basic shares like Yahoo's marketCap and the
# other Mag7 rows, so ANT's total shows ~$1.3T, not $2T.
# Total raised $107.3bn = $81.3bn IPO + a $26bn CONCURRENT PRIVATE PLACEMENT
# (~313M non-voting Class N shares at $83, to Google 10, Nvidia 10, AMD 2.5,
# Broadcom / Micron / Microsoft 1 each, TSMC 0.5 $bn at the midpoint). Those
# are strategic holdings, so — like MSCI / S&P float rules — they are NOT
# counted as free float (press says 7.4 % of shares outstanding are publicly
# offered, which matches 980M / 13.09B). Reports conflict on whether the
# placement shares are locked up at all.
# Lock-ups (BigGo, 2026-11-19; tranche sizes not published): co-founders
# and holders > 0.5 % locked 365 days (→ ~2027-11-19); other existing
# holders incl. employees released in stages over 180 days (through ~May
# 2027), up to 10 % of their holdings tradable from day one. The employee
# stake is not disclosed, so the schedule below only holds the IPO point
# and stays flat. EXTEND IT once the tranches are known, otherwise the
# float will be held at ~7.5 % whenever yfinance's floatShares diverges
# from it by more than 15 %.
ANT_UNLOCK_SCHEDULE = [
    (datetime(2026, 11, 19, tzinfo=timezone.utc), 7.5),   # IPO: ~980M of ~13.09B shares
]

# Expected free-float milestones shown in the Mag7 legend tooltip (ⓘ next
# to the name), as {when, text}. Display only — NOT used in the calculation,
# which follows ANT_UNLOCK_SCHEDULE / yfinance floatShares. Sources: press
# coverage on IPO day (BigGo, VKTR, TrendingTopics, Yahoo, NZZ); tranche
# sizes for the 180-day release are not published. Update together with
# ANT_UNLOCK_SCHEDULE when the prospectus terms are known.
FLOAT_MILESTONES = {
    "ANT": {
        "title": "Expected free-float increase (tranche sizes not published)",
        "items": [
            {"when": "19.11.2026", "text": "IPO: 980M shares = 7.4 % of shares outstanding (5.4 % diluted). "
                                           "Employees and small holders may sell up to 10 % of their shares from day one."},
            {"when": "by ~19.12.2026", "text": "Greenshoe: up to ~147M more shares (~$12bn) → ~8.5 %."},
            {"when": "to ~18.05.2027", "text": "180-day lock-up: other existing holders incl. employees released in stages."},
            {"when": "~19.11.2027", "text": "365-day lock-up ends: 7 co-founders (~240M shares each ≈ 12.8 %) "
                                            "and holders above 0.5 %."},
            {"when": "not float", "text": "Strategic holders: Amazon ~14.7 %, Alphabet ~13.7 %, and the $26bn "
                                          "private placement (Nvidia, AMD, Broadcom, Micron, Microsoft, TSMC)."},
        ],
        "note": "The card keeps today's float (Yahoo floatShares) until the tranche sizes are known.",
    },
    # Summary of SPCX_UNLOCK_SCHEDULE (keep both in sync).
    "SPCX": {
        "title": "Free-float unlock schedule (approximate)",
        "items": [
            {"when": "11.06.2026", "text": "IPO: 4.9 % of shares outstanding (≈4.2 % before the greenshoe)."},
            {"when": "08.08–24.10.2026", "text": "Lock-up expiry, early tranches released in stages → ~25 %."},
            {"when": "08.12.2026", "text": "Next tranche → ~27.6 %."},
            {"when": "~01.01.2027", "text": "Accelerated and normal tranches converge → ~40 %."},
            {"when": "02–06.2027", "text": "Monthly releases → ~51 %."},
            {"when": "~12.06.2027", "text": "Day 366: Musk's 46.1 % stake becomes sellable → ~97 %."},
            {"when": "~09.2027", "text": "Full unlock → 100 %."},
        ],
        "note": "Reconstructed from a third-party infographic based on the 17.06.2026 prospectus; "
                "eligible to sell ≠ actually sold. The card interpolates this schedule.",
    },
}

# Tickers whose free float is anchored on an unlock schedule (see
# fetch_live_float_cap()).
FLOAT_UNLOCK_SCHEDULES = {
    "SPCX": SPCX_UNLOCK_SCHEDULE,
    "ANT":  ANT_UNLOCK_SCHEDULE,
}

def scheduled_float_pct(ticker, as_of=None):
    """
    Free float % implied by FLOAT_UNLOCK_SCHEDULES[ticker] for `as_of`
    (default: now), linearly interpolated between the schedule's milestone
    dates. Flat at the first milestone's % before the schedule starts, flat
    at the last milestone's % once past it.
    """
    as_of = as_of or datetime.now(timezone.utc)
    pts = FLOAT_UNLOCK_SCHEDULES[ticker]
    if as_of <= pts[0][0]:
        return pts[0][1]
    if as_of >= pts[-1][0]:
        return pts[-1][1]
    for (d0, p0), (d1, p1) in zip(pts, pts[1:]):
        if d0 <= as_of <= d1:
            frac = (as_of - d0).total_seconds() / (d1 - d0).total_seconds()
            return p0 + frac * (p1 - p0)
    return pts[-1][1]

def spcx_scheduled_float_pct(as_of=None):
    return scheduled_float_pct("SPCX", as_of)

# ── MAG7 Market Cap ──────────────────────────────────────────────────────────
# Baseline market caps at Q1 2026 (31 March 2026), in USD trillions.
# Source: Bloomberg / public filings, rounded to 2 decimal places.
# Free float market caps at Q1 2026 baseline (total market cap × free float %).
# Free float % source: MSCI / Bloomberg estimates.
MAG7_BASELINE = [
    {"name": "Apple",     "ticker": "AAPL", "totalT": 3.11,  "freeFloat": 0.995},
    {"name": "Microsoft", "ticker": "MSFT", "totalT": 2.83,  "freeFloat": 0.995},
    {"name": "Nvidia",    "ticker": "NVDA", "totalT": 2.52,  "freeFloat": 0.975},
    {"name": "Amazon",    "ticker": "AMZN", "totalT": 2.07,  "freeFloat": 0.940},
    # Alphabet: yfinance's `marketCap` field is company-wide no matter which
    # class ticker you query (verified live: GOOGL and GOOG both report
    # ~$4.17T) — so only GOOGL is fetched (see get_company_market_cap());
    # a separate GOOG entry would double-count Alphabet. Fallback totalT
    # below combines the old GOOGL (1.98T) + GOOG (1.64T) baseline values.
    {"name": "Alphabet",  "ticker": "GOOGL","totalT": 3.62,  "freeFloat": 0.930},
    {"name": "Meta",      "ticker": "META", "totalT": 1.61,  "freeFloat": 0.860},
    {"name": "Tesla",     "ticker": "TSLA", "totalT": 0.79,  "freeFloat": 0.840},
    # SpaceX (SPCX): Nasdaq IPO 2026-06-12. Too recent for the baseline-scaling
    # method used below (fetch_weekly's 1y/weekly series has <10 closes so far,
    # and there is no pre-IPO price to compare against 31 March 2026 anyway).
    # Instead computed live every run as price × floatShares via
    # fetch_live_float_cap() — floatShares, not sharesOutstanding, because Musk
    # retains ~42% equity / ~85% voting power through multi-class shares, so
    # total shares outstanding materially overstates the public float.
    # totalT/freeFloat here are only the fallback if the live fetch fails.
    {"name": "SpaceX",    "ticker": "SPCX",  "totalT": 2.419, "freeFloat": 0.043, "live_float": True},
    # Anthropic (ANT): Nasdaq IPO 2026-11-19 — same live_float treatment as
    # SpaceX (see ANT_UNLOCK_SCHEDULE). Fallback = IPO-day figures.
    # diluted_shares: ~18.14B fully diluted (options / RSUs incl.; CNN,
    # 2026-11-19), the base of the "$2tn" press valuation. Yahoo has no
    # diluted count, so it is a constant; shown in the legend only, never
    # used for the float cap or the total.
    {"name": "Anthropic", "ticker": "ANT",   "totalT": 1.30,  "freeFloat": 0.075, "live_float": True,
     "diluted_shares": 18.14e9},
]

# ── Long-Term Market Summary config ─────────────────────────────────────────
# All returns will be calculated in CHF, annualized.
# ticker = None → no ETF available; show "—"
LONGTERM_MARKETS = [
    # All ETFs are Irish UCITS (or Swiss-domiciled) to reflect tax-efficient Swiss investor experience.
    # US-domiciled ETFs (SPY, EEM) excluded: higher withholding tax drag (~15% on dividends).
    # Exception: EFA (Intl Developed ex US) — see its row below and CLAUDE.md.
    #
    # name,                       ticker,        ccy,   group,   index / ETF description
    ("CH Market (SPI)",           "__SPI_SIX__", "CHF", "Stocks", "SPI TR (SIX index) + CHSPI.SW UCITS"),
    ("US Stock Market",           "CSPX.L",      "USD", "Stocks", "iShares Core S&P 500 UCITS ETF (LSE USD, Irish domicile, since 2010); before 2010: S&P 500 Total Return index"),
    ("Intl Developed ex US",      "EFA",         "USD", "Stocks", "iShares MSCI EAFE ETF (NYSEArca, US domicile, since 2001 — deliberate exception to the UCITS-only convention above for 25yr history depth, see CLAUDE.md)"),
    ("Emerging Markets",          "IEEM.SW",     "USD", "Stocks", "iShares MSCI EM UCITS ETF (SIX, Irish domicile, since 2009); before 2009: iShares MSCI EM ETF (EEM, US-listed)"),
    ("Global Real Estate",        "IWDP.L",      "GBP", "Stocks", "iShares Dev. Mkts Property Yield UCITS ETF (LSE, Irish domicile, since 2009, unhedged CHF)"),
    ("Swiss Real Estate",         "SRECHA.SW",   "CHF", "Stocks", "iShares Swiss Real Estate ETF (SIX, since 2011)"),
    ("Swiss Bond Index",          "CSBGC7.SW",   "CHF", "Bonds",  "iShares Swiss Domestic Government Bond 3-7yr ETF (SIX, since 2008 — switched from the corporate-only CHCORP.SW 2026-09-17, see CLAUDE.md)"),
    ("Global Bonds (CHF hedged)", "AGGS.SW",     "CHF", "Bonds",  "iShares Core Global Aggregate Bond UCITS ETF CHF Hedged (SIX, since 2018 — switched from the EUR-hedged AGGH.SW 2026-09-17, see CLAUDE.md)"),
]

# SPI TR (SIX) monthly history, already in CHF, 1987 onwards. It is checked
# into the repo (copied from ~/portfolio-backtest/data/cache/spi_six_merged.csv)
# because the GitHub Actions runner has no access to that local file. Without it
# the SPI silently fell back to CHSPI.SW alone (since ~2014), so 15Y/20Y were blank.
# Only the pre-ETF part (before CHSPI.SW inception) is used, so this file never
# needs refreshing.
SPI_SIX_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "data", "spi_six_tr_monthly.csv")

LONGTERM_PERIODS = [1, 5, 10, 15, 20]   # years

# Longer-history series spliced in BEFORE a LONGTERM_MARKETS ETF's inception,
# so the 20Y column isn't blank just because the UCITS fund is younger than 20
# years (set up 2026-10-07). Same currency as the ETF it extends. Only the
# pre-inception months are taken from the proxy, rescaled to the ETF's first
# close, so 1Y-10Y (and 15Y where the ETF is old enough) stay pure ETF data.
# Caveat: the proxy part ignores the UCITS fund's fees / withholding-tax drag.
# No such proxy was found for Global Real Estate or Swiss Real Estate (nothing
# on Yahoo before 2007-11), so those stay blank at 20Y.
LONGTERM_PRE_INCEPTION_PROXIES = {
    "CSPX.L":  "^SP500TR",   # S&P 500 Total Return index (USD, since 1988)
    "IEEM.SW": "EEM",        # iShares MSCI EM ETF (USD, US-listed, since 2003)
}

# ── World Value Factor vs World Cap-Weighted ────────────────────────────────
# Set up 2026-09-17. Same principle as the Mag7 section — one live ratio
# read on megacap concentration/valuation — but here comparing a value-factor
# ETF against its cap-weighted parent instead of a subset against its whole.
WORLD_VALUE_TICKER = "IWVL.SW"        # iShares Edge MSCI World Value Factor UCITS ETF (ISIN IE00BP3QZB59)
WORLD_CAPWEIGHTED_TICKER = "SWDA.SW"  # iShares Core MSCI World UCITS ETF (ISIN IE00B4L5Y983) — chosen over
                                       # a generic "MSCI World" proxy because it's the same fund family
                                       # (BlackRock/iShares), same SIX listing, same USD share class as
                                       # IWVL.SW, so the ratio isn't muddied by cross-provider tracking
                                       # differences or an FX/domicile mismatch.

# IWVL tracks MSCI World ENHANCED Value (a concentrated ~400-name selection,
# cap-weighted within that selection by a value score) — NOT MSCI World
# VALUE WEIGHTED (which re-weights the FULL ~1,500-name World universe by
# value score instead of selecting a subset). The two indices can diverge
# meaningfully; this note exists so the dashboard doesn't imply the broader,
# academic "value factor" when it's actually showing this one ETF's index.
WORLD_VALUE_METHODOLOGY_NOTE = (
    "IWVL tracks the MSCI World Enhanced Value Index — a concentrated selection "
    "of the ~400 highest-value-scoring names out of the ~1,500-name MSCI World "
    "universe, cap-weighted within that selection. This is NOT the same as the "
    "MSCI World Value Weighted Index, which re-weights the full MSCI World "
    "universe by value score rather than selecting a subset — the two can "
    "diverge meaningfully. SWDA (iShares Core MSCI World) is the standard "
    "cap-weighted parent index used here as the benchmark."
)

# ── World Quality Factor vs World Cap-Weighted ──────────────────────────────
# Set up 2026-09-17. Same pattern as World Value above — same fund family
# (iShares Edge MSCI World Factor), same launch date (Oct 2014) and TER
# (0.25%) as IWVL, benchmarked against the same SWDA cap-weighted parent.
WORLD_QUALITY_TICKER = "IWQU.SW"  # iShares Edge MSCI World Quality Factor UCITS ETF (ISIN IE00BP3QZ601)

# MSCI World Sector Neutral Quality is used here as a proxy for the
# Fama-French/Dimensional "Profitability" factor (RMW) in the "3 dimensions
# of expected return" framework (small cap / value / profitability) — but
# it's not an exact match. Dimensional defines profitability on operating
# profitability alone; MSCI Quality also folds in leverage and earnings
# stability. Dimensional's own "High Profitability" ETFs (DUHP for US, DIHP
# for international) match the strict definition, but are US-listed only
# with no single World-wide fund, so weren't used here — staying within the
# same SIX-listed iShares Edge World Factor family as IWVL avoids mixing
# fund providers within one dashboard section.
WORLD_QUALITY_METHODOLOGY_NOTE = (
    "IWQU tracks the MSCI World Sector Neutral Quality Index — three "
    "equally-weighted criteria (high ROE, low financial leverage, stable "
    "earnings growth), sector-neutral vs the parent MSCI World. This is used "
    "here as a proxy for the Fama-French/Dimensional Profitability factor "
    "(RMW), but is NOT an exact match: Dimensional defines profitability on "
    "operating profitability alone, while MSCI Quality also folds in "
    "leverage and earnings stability. Dimensional's own 'High Profitability' "
    "ETFs (DUHP for US, DIHP for international) match the strict definition, "
    "but are US-listed only with no single World-wide fund, so weren't used "
    "here — this stays within the same SIX-listed iShares Edge World Factor "
    "family as IWVL. SWDA (iShares Core MSCI World) is the standard "
    "cap-weighted parent index used here as the benchmark."
)

# ── World Small Cap vs World Cap-Weighted ────────────────────────────────────
# Set up 2026-09-17. Third leg of the same "3 dimensions of expected return"
# trio as Value/Quality above — this is the actual small-cap dimension rather
# than a large-cap factor tilt, so unlike IWVL/IWQU it's a genuine size-segment
# index fund (MSCI World Small Cap), not an "Edge Factor" product.
WORLD_SMALLCAP_TICKER = "WSML.L"  # iShares MSCI World Small Cap UCITS ETF USD (Acc) (ISIN IE00BF4RFH31)

# No SIX-listed World Small Cap fund exists from iShares (checked via
# yfinance) — WSML only lists on LSE, same as the EXUS.L precedent used
# elsewhere in this dashboard for the same reason. Still same fund provider
# (BlackRock/iShares) and same USD share class as SWDA.SW, so the ratio
# isn't muddied by an FX/domicile mismatch, only a different exchange.
WORLD_SMALLCAP_METHODOLOGY_NOTE = (
    "WSML tracks the MSCI World Small Cap Index — the small-cap segment of "
    "the MSCI World Investable Market Index (IMI), a genuine size-based "
    "index rather than a large-cap 'size factor' tilt. No SIX-listed version "
    "of this fund exists, so WSML.L (LSE) is used instead — still the same "
    "fund provider (BlackRock/iShares) and USD share class as SWDA.SW, "
    "avoiding any FX/domicile mismatch in the ratio. SWDA (iShares Core "
    "MSCI World) is the standard cap-weighted parent index used here as "
    "the benchmark."
)

# ── ETF holdings (MSCI ACWI country weights, S&P 500 top 10) ────────────────
# Set up 2026-07-23. Replaces the static country-weight tables previously
# hardcoded in longterm.html with a daily fetch of each ETF's own holdings
# file, aggregated fresh every run — see fetch_etf_holdings() below.
ETF_HOLDINGS_SOURCES = {
    "ACWI": {
        "primary": "ishares",
        # iShares redesigned their site (~2026-07); the old numeric-id
        # ".ajax?fileType=csv&..." endpoint now just 302s into the HTML
        # product page. This static "latest-holdings.csv" path (found by
        # inspecting the product page's hidden "Download Holdings CSV"
        # link) is the current one and needs no query params.
        "ishares_url": "https://www.ishares.com/us/products/239600/ishares-msci-acwi-etf/latest-holdings.csv",
        "ishares_params": {},
    },
    # ITOT (S&P Total Market, ~2,500 US stocks): universe for the
    # "largest US stocks" cards (largest_stocks.py), added 2026-11-07.
    "ITOT": {
        "primary": "ishares",
        "ishares_url": "https://www.ishares.com/us/products/239724/ishares-core-sp-total-us-stock-market-etf/latest-holdings.csv",
        "ishares_params": {},
    },
    "SPY": {
        "primary": "ssga",
        "ssga_url": "https://www.ssga.com/us/en/individual/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx",
    },
}

# MSCI ACWI country weights measure free-float-adjusted weight per the
# official MSCI (index provider, licensed to iShares for the ACWI ETF)
# methodology — not an in-house approximation — when fetched from the
# primary ishares.com source. See calc_acwi_country_weights().
ACWI_METHODOLOGY_NOTE = (
    "Free-float-adjusted country weight per the official MSCI ACWI index "
    "methodology (as implemented by the iShares MSCI ACWI ETF, ticker "
    "ACWI), recomputed every run from ACWI's live daily holdings file — "
    "not a static approximation, when sourced from ishares.com."
)

# How many top-by-weight holdings to classify by country when the primary
# ishares.com source (which has a per-holding Location field) is down and
# we fall back to stockanalysis.com (which doesn't). Keeps the degraded
# path's runtime bounded — see calc_acwi_country_weights().
ACWI_FALLBACK_COUNTRY_TOP_N = 100

SPY_TOP10_N = 10
SPY_TOP10_HISTORY_YEARS = 10

# The S&P 500's actual top-10 membership changed over time (e.g. NVDA wasn't
# always there), and there's no free dataset of historical index composition,
# so a genuine historical "top-10 combined weight" series can't be
# reconstructed exactly. Instead we approximate: rank TODAY's ~500 SPY
# constituents by an approximate market cap at each past date (each
# company's today-known weight scaled by its own price move since), and sum
# whichever 10 come out largest AT THAT DATE — not fixed to today's top 10.
# See calc_spy_top10_history_approx() for the full derivation.
SPY_TOP10_HISTORY_METHODOLOGY_NOTE = (
    "Approximation, not an exact historical reconstruction: ranks TODAY's "
    "~500 S&P 500 constituents by an approximate market cap at each past "
    "date (today's known weight scaled by that company's own share-price "
    "move since), and sums whichever 10 were largest at that date — so the "
    "named top 10 can and does change across the chart, it isn't fixed to "
    "today's top 10. Two caveats remain: (1) the universe is limited to "
    "today's constituents, so a company since removed from the index "
    "(bankruptcy, M&A, relegation) isn't counted even if it was genuinely "
    "top-10 at some past date; (2) each company's share count is assumed "
    "roughly constant, ignoring buybacks/issuance, which tends to understate "
    "historical weight for buyback-heavy names (AAPL, META, GOOGL, ...)."
)

# ── Hilfsfunktionen ──────────────────────────────────────────────────────────

def _splice_pre_inception(primary, older):
    """
    Extend `primary` [(ts, price)] backwards with the part of `older` that
    predates primary's first point, rescaled so the two series join smoothly.
    Returns primary unchanged if there is nothing to splice.
    """
    if not primary or not older:
        return primary
    start_ts, start_px = primary[0]
    older_pre = [(t, v) for t, v in older if t < start_ts]
    older_at_start = [v for t, v in older if t <= start_ts]
    if not older_pre or not older_at_start or not older_at_start[-1]:
        return primary
    scale = start_px / older_at_start[-1]
    return [(t, v * scale) for t, v in older_pre] + list(primary)

def _build_spi_chf_series():
    """
    Best-quality SPI CH Market monthly series in CHF:
    1. Download CHSPI.SW ETF (clean, reliable, from ~2014)
    2. Prepend SIX TR index data (from backtest cache, 1987–splice)
       normalised to the ETF level at the overlap date.
    This gives accurate 1Y/5Y/10Y from the ETF and valid 15Y/20Y from the index.
    """
    try:
        # --- A) CHSPI.SW ETF (primary, reliable) ---
        etf = fetch_monthly_max("CHSPI.SW")
        if not etf:
            return None

        # --- B) SIX TR index (long history) ---
        six_raw = load_spi_six_series()
        if not six_raw:
            print("\n  ⚠ SPI SIX history missing, CHSPI.SW only (15Y/20Y will be blank)")
            return etf

        # --- C) Splice: SIX before ETF inception, rescaled to the ETF level ---
        return _splice_pre_inception(etf, six_raw)
    except Exception as e:
        print(f"\n  ⚠ SPI splice error: {e}")
        return None

def load_spi_six_series():
    """Load SPI TR monthly series from portfolio-backtest cache. Returns [(ts_int, price)]."""
    try:
        import pandas as pd
        df = pd.read_csv(SPI_SIX_CSV, index_col=0, parse_dates=True)
        s  = df.iloc[:, 0].dropna()
        return [(int(ts.timestamp()), float(v)) for ts, v in s.items()]
    except Exception as e:
        print(f"  ⚠ Could not load SPI SIX CSV: {e}")
        return None

def calc_world_mktcap(fx_weekly, cached_series=None):
    """
    Update World Market Cap dollar values by scaling the Q2-2026 baseline
    (Dimensional Q2 2026 market review, as of 30 June 2026) forward using
    each region's ETF price performance (in USD).
    cached_series: dict {ticker: [(ts, price), ...]} — reuses already-downloaded data.
    Percentages are re-derived from the updated dollar values.
    Returns a dict ready for live_data.js.
    """
    baseline_ts = int(MKTCAP_BASELINE_DATE.timestamp())
    results = []
    total_updated = 0.0

    for region in WORLD_MKTCAP_BASELINE["regions"]:
        ticker = region["etf"]
        try:
            # Prefer cached data to avoid duplicate downloads / rate-limit hits
            if cached_series and ticker in cached_series:
                series = cached_series[ticker]
            else:
                series = fetch_monthly_max(ticker)
            if not series or len(series) < 2:
                raise ValueError("no data")

            # Baseline price = close of the last monthly bar at or before the
            # baseline date. yfinance labels monthly bars on the 1st of the
            # month but Close is that month's closing price, so a 30-June
            # baseline must resolve to the June bar (labelled 2026-06-01), not
            # snap forward to July. Mirrors the "last completed month" logic
            # used for the current price just below.
            at_or_before = [(t, v) for t, v in series if t <= baseline_ts]
            base_price = at_or_before[-1][1] if at_or_before else series[0][1]

            # Last completed month-end
            now = datetime.now(timezone.utc)
            cutoff = datetime(now.year, now.month, 1, tzinfo=timezone.utc).timestamp() - 1
            completed = [(t, v) for t, v in series if t <= cutoff]
            curr_price = completed[-1][1] if completed else series[-1][1]

            growth = curr_price / base_price
            updated_T = round(region["trillions"] * growth, 1)
        except Exception:
            # Fallback to baseline value
            updated_T = region["trillions"]

        results.append({
            "name":      region["name"],
            "trillions": updated_T,
            "color":     region["color"],
        })
        total_updated += updated_T

    # Re-derive percentages
    for r in results:
        r["pct"] = round(r["trillions"] / total_updated * 100)

    # Fix rounding so pcts sum to 100
    diff = 100 - sum(r["pct"] for r in results)
    if diff != 0:
        results[0]["pct"] += diff   # absorb rounding into largest segment

    return {
        "baseline":   WORLD_MKTCAP_BASELINE["date"],
        "updatedTo":  datetime.now(timezone.utc).strftime("%d.%m.%Y"),
        "totalT":     round(total_updated, 1),
        "regions":    results,
    }

# Same set as DM_EX_US_COUNTRIES in longterm.html — keep in sync. Used to turn
# ACWI country weights into Japan's share of "International Developed".
DM_EX_US_COUNTRIES = {
    "Japan", "United Kingdom", "Canada", "France", "Switzerland", "Germany",
    "Australia", "Netherlands", "Spain", "Hong Kong", "Italy", "Sweden",
    "Denmark", "Singapore", "Belgium", "Finland", "Norway", "Israel",
    "New Zealand", "Ireland", "Austria", "Portugal",
}

def japan_pct_of_intl_dev(acwi):
    """
    Japan's share (0-1) of International Developed, from ACWI country weights,
    the same split the World Market Cap drilldown shows. None unless the
    weights come from the official iShares file (the stockanalysis fallback
    infers countries per ticker, too rough to anchor a baseline on).
    """
    if not acwi or acwi.get("source") != "ishares":
        return None
    dm = {c["name"]: c["pct"] for c in acwi["countries"] if c["name"] in DM_EX_US_COUNTRIES}
    total = sum(dm.values())
    return dm["Japan"] / total if dm.get("Japan") and total else None

def fetch_usdjpy_month_end():
    """
    {YYYY-MM: JPY per USD, last observation of the month} from FRED DEXJPUS
    (daily, since 1971; Yahoo's JPY=X only starts in 1996). Default requests
    User-Agent on purpose, see CLAUDE.md (hyperscaler funding FRED quirks).
    Returns {} on failure.
    """
    for _ in range(3):
        try:
            r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXJPUS", timeout=30)
            r.raise_for_status()
            out = {}
            for row in csv.DictReader(io.StringIO(r.text)):
                v = row.get("DEXJPUS")
                if v and v != ".":
                    out[row["observation_date"][:7]] = float(v)   # rows are chronological: last one wins
            return out
        except Exception:
            continue
    return {}

US_SHARE_HISTORY_METHODOLOGY_NOTE = (
    "Both lines are approximations, not official index series. Each region's market cap at a past "
    "month is its Q2-2026 Dimensional baseline (Russell 3000 / MSCI World ex USA IMI / MSCI EM IMI, "
    "as in the donut above) scaled backward by a price index, without dividends (paid-out cash "
    "leaves market cap). Solid line: all three regions, via SPY / EFA / EEM, from 2003 (EEM "
    "inception); EFA excludes Canada and is large/mid cap only. Dashed line: US vs developed "
    "markets only (no emerging markets), S&P 500 vs MSCI World price index (USD) with Intl Developed "
    "as the residual, from 1972 (the oldest MSCI World history on Yahoo Finance). Emerging markets "
    "cannot be included before 2003 with free data, so the dashed line sits above the solid one by "
    "roughly the EM share. Share counts are assumed constant: net issuance outside the US and "
    "buybacks inside it are ignored, which very likely understates the US share in the early "
    "decades — treat pre-1990 values as indicative only. "
    "Japan: Nikkei 225 (price-weighted, 225 stocks, not cap-weighted like TOPIX, which Yahoo does "
    "not carry) converted to USD with the FRED yen rate and anchored on Japan's share of "
    "International Developed in today's MSCI ACWI weights; it tracks Japan's true cap only roughly."
)

def calc_us_share_history(japan_intl_dev_share=None):
    """
    Evolution of the US share of world market cap, using the SAME three-region
    definition and proxies as calc_world_mktcap() so the last point matches
    the donut: each region's baseline dollar cap is scaled backward (and
    forward) by its ETF's price return relative to the baseline month.
    Monthly, from the first month all three ETFs have data (EEM, 2003-04),
    up to the last completed month (same cutoff as calc_world_mktcap()).
    Prices are unadjusted closes: total-return series would count dividends
    as market-cap growth. Returns {"asOf", "history": [{"date", "us_pct"}],
    "note"}; empty history if any ETF fails.
    """
    regions = WORLD_MKTCAP_BASELINE["regions"]
    base_month = MKTCAP_BASELINE_DATE.strftime("%Y-%m")
    now = datetime.now(timezone.utc)
    last_complete = (datetime(now.year, now.month, 1, tzinfo=timezone.utc) - timedelta(days=1)).strftime("%Y-%m")

    by_month = {}
    for r in regions:
        series = fetch_monthly_max(r["etf"], auto_adjust=False)
        if not series:
            return {"asOf": None, "history": [], "note": US_SHARE_HISTORY_METHODOLOGY_NOTE}
        by_month[r["etf"]] = {
            datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m"): px for ts, px in series
        }
        if base_month not in by_month[r["etf"]]:
            return {"asOf": None, "history": [], "note": US_SHARE_HISTORY_METHODOLOGY_NOTE}

    months = sorted(set.intersection(*(set(m) for m in by_month.values())))
    points = []
    for m in months:
        if m > last_complete:
            continue
        caps = [r["trillions"] * by_month[r["etf"]][m] / by_month[r["etf"]][base_month] for r in regions]
        points.append({"date": m + "-01", "us_pct": round(caps[0] / sum(caps) * 100, 1)})

    # Developed-only line, back to the start of the MSCI World price index on
    # Yahoo (1972). Baseline: US + Intl Developed = Russell 3000 + MSCI World
    # ex USA IMI. World cap = baseline x index ratio; Intl Developed = World - US.
    developed = []
    us_base  = regions[0]["trillions"]
    dev_base = regions[0]["trillions"] + regions[1]["trillions"]
    us_ix    = fetch_month_end_closes("^GSPC")
    world_ix = fetch_month_end_closes("^990100-USD-STRD")
    if base_month in us_ix and base_month in world_ix:
        for m in sorted(set(us_ix) & set(world_ix)):
            if m > last_complete:
                continue
            us_cap    = us_base  * us_ix[m]    / us_ix[base_month]
            world_cap = dev_base * world_ix[m] / world_ix[base_month]
            developed.append({"date": m + "-01", "us_pct": round(us_cap / world_cap * 100, 1)})

    # Japan: Nikkei 225 in USD (via FRED yen rate), baseline = Japan's share of
    # the Intl Developed baseline. Two denominators like the US lines: the
    # three-region total (2003+) and developed markets only (1972+).
    japan = {"baselineT": None, "history": [], "historyDeveloped": []}
    if japan_intl_dev_share:
        jp_base = regions[1]["trillions"] * japan_intl_dev_share
        japan["baselineT"] = round(jp_base, 1)
        nk, fx = fetch_month_end_closes("^N225"), fetch_usdjpy_month_end()
        if base_month in nk and base_month in fx:
            jp_cap = lambda m: jp_base * (nk[m] / nk[base_month]) * (fx[base_month] / fx[m])
            world_by_month = {}
            for m in months:
                if m <= last_complete:
                    world_by_month[m] = sum(r["trillions"] * by_month[r["etf"]][m] / by_month[r["etf"]][base_month] for r in regions)
            for m, tot in world_by_month.items():
                if m in nk and m in fx:
                    japan["history"].append({"date": m + "-01", "pct": round(jp_cap(m) / tot * 100, 1)})
            for m in sorted(set(us_ix) & set(world_ix) & set(nk) & set(fx)):
                if m <= last_complete:
                    world_cap = dev_base * world_ix[m] / world_ix[base_month]
                    japan["historyDeveloped"].append({"date": m + "-01", "pct": round(jp_cap(m) / world_cap * 100, 1)})

    return {
        "asOf": points[-1]["date"] if points else None,
        "history": points,
        "historyDeveloped": developed,
        "japan": japan,
        "note": US_SHARE_HISTORY_METHODOLOGY_NOTE,
    }

def calc_mag7(world_total_t):
    """
    Compute free float market cap for each MAG7 + SpaceX + Anthropic company.
    For established listed stocks: live total market cap via
    get_company_market_cap() — the same source calc_mag7_cap_weighted() uses
    on the YTD tab — × each company's free-float % (MSCI/Bloomberg estimate,
    a slow-moving structural figure, not the source of the earlier tab
    divergence). This section's "trillions" is a free-float cap, unlike the
    YTD tab's cap-weighted weights which use full market cap, so the two
    tabs' weights will be close but not bit-identical — that residual gap
    (≲1pt per company) is the intentional free-float discount, not a bug.
    For live_float entries (SpaceX/SPCX, Anthropic/ANT, IPOs too recent for a Q1-2026
    baseline and whose sharesOutstanding/floatShares both need correction):
    computed directly each run as live price × floatShares via
    fetch_live_float_cap().
    For static entries (no ticker at all): baseline free float cap kept fixed.
    Returns combined free float $ trillions + % of world / % of US market.
    """
    total_ff = 0.0
    stocks_out = []
    for stock in MAG7_BASELINE:
        ticker       = stock["ticker"]
        baseline_ff  = round(stock["totalT"] * stock["freeFloat"], 3)  # free float at baseline
        display_totalT     = stock["totalT"]
        display_freeFloat  = round(stock["freeFloat"] * 100, 1)

        if stock.get("live_float"):
            # No valid pre-IPO baseline price exists (e.g. SpaceX/SPCX) — compute
            # directly from live price × floatShares instead of scaling a baseline.
            live = fetch_live_float_cap(ticker)
            if live:
                updated_ff        = round(live["float_cap_t"], 3)
                display_totalT    = round(live["total_cap_t"], 3)
                display_freeFloat = round(live["free_float_pct"], 1)
                note = "live"
            else:
                updated_ff = baseline_ff
                note = "fallback"
        elif stock.get("static") or not ticker:
            # Private / no ticker: keep free float cap fixed
            updated_ff = baseline_ff
            note = "private"
        else:
            live_cap = get_company_market_cap(ticker)
            if live_cap:
                display_totalT = round(live_cap / 1e12, 3)
                updated_ff = round(display_totalT * stock["freeFloat"], 3)
                note = "live"
            else:
                updated_ff = baseline_ff
                note = "fallback"

        diluted_t = None
        if stock.get("diluted_shares") and stock.get("live_float") and note == "live":
            diluted_t = round(live["price"] * stock["diluted_shares"] / 1e12, 3)

        stocks_out.append({
            "dilutedT":  diluted_t,
            "floatMilestones": FLOAT_MILESTONES.get(ticker),
            "name":      stock["name"],
            "ticker":    ticker or "—",
            "trillions": updated_ff,
            "totalT":    display_totalT,
            "freeFloat": display_freeFloat,
            "note":      note,
        })
        total_ff += updated_ff

    total_ff = round(total_ff, 1)
    # US market = ~63% of world total
    us_market_t  = world_total_t * 0.63 if world_total_t else None
    us_pct   = round(total_ff / us_market_t  * 100) if us_market_t  else None
    world_pct = round(total_ff / world_total_t * 100) if world_total_t else None

    return {
        "totalT":    total_ff,
        "worldPct":  world_pct,
        "usPct":     us_pct,
        "stocks":    stocks_out,
    }

def get_company_market_cap(ticker):
    """
    Single source of truth for a Mag7 company's live total market cap.
    Called by BOTH calc_mag7_cap_weighted() (YTD tab) and calc_mag7()
    (Long Term Summary tab) so the two tabs price each company identically.

    Before this was unified, calc_mag7() priced companies from a static
    Q1-2026 baseline scaled forward by price only, while
    calc_mag7_cap_weighted() used live data — the two silently drifted apart
    (e.g. Nvidia showed ~23% weight on one tab, ~16% on the other, purely
    from the stale baseline).

    Reads yfinance's own `marketCap` field directly rather than computing
    price × sharesOutstanding ourselves: `marketCap` is Yahoo's own
    company-level figure and is already correct across multi-class share
    structures (verified live: GOOGL and GOOG both report ~$4.17T for
    Alphabet), whereas the raw `sharesOutstanding` field is exactly what
    silently undercounted SpaceX/SPCX (see fetch_live_float_cap()). Using
    `marketCap` directly sidesteps that whole class of bug instead of
    re-deriving it per caller. The 7 Mag7 tickers have stable, well-covered
    yfinance data, so no further cross-check is needed here.
    """
    try:
        info = yf.Ticker(ticker).info
        cap = info.get("marketCap")
        return float(cap) if cap else None
    except Exception:
        return None

def _parse_ishares_csv(raw_text):
    """
    Parse an iShares 'Data Download' holdings CSV. Layout: several
    disclaimer/metadata lines, then a header row starting with 'Ticker,',
    then one row per holding, then a disclaimer footer. The 'Location'
    column is the per-holding country, which is what makes this format
    suitable for MSCI-style country aggregation (stockanalysis.com's
    holdings table, used as fallback below, has no such column).
    """
    lines = raw_text.splitlines()
    header_idx = next((i for i, l in enumerate(lines) if l.startswith("Ticker,")), None)
    if header_idx is None:
        return None
    reader = csv.DictReader(lines[header_idx:])
    holdings = []
    for row in reader:
        ticker = (row.get("Ticker") or "").strip()
        weight_raw = (row.get("Weight (%)") or "").strip()
        if not ticker or not weight_raw:
            continue
        try:
            weight = float(weight_raw)
        except ValueError:
            continue
        try:
            mv = float((row.get("Market Value") or "").replace(",", ""))
        except ValueError:
            mv = None
        holdings.append({
            "symbol":      ticker,
            "name":        (row.get("Name") or "").strip(),
            "weight_pct":  weight,
            "country":     (row.get("Location") or "").strip() or None,
            # Extra fields (ishares only), used by the per-country stock
            # drill-down in calc_acwi_country_weights(): the weight column
            # has only 2 decimals, market value gives exact shares.
            "market_value": mv,
            "asset_class": (row.get("Asset Class") or "").strip() or None,
            "sector":      (row.get("Sector") or "").strip() or None,
        })
    return holdings or None

def _parse_ssga_xlsx(raw_bytes):
    """
    Parse an SSGA 'holdings-daily-us-en-<ticker>' xlsx file. Layout: 3
    metadata rows, a blank row, a header row (Name/Ticker/.../Weight/...),
    then one row per holding, then blank padding rows. No per-holding
    country/location field is included (SPY doesn't need one — S&P 500
    top 10 is ranked by weight only).
    """
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    header_idx = next(
        (i for i, r in enumerate(rows) if r and r[0] == "Name" and "Ticker" in r), None
    )
    if header_idx is None:
        return None
    header = [str(h).strip() if h else "" for h in rows[header_idx]]
    col = {name: idx for idx, name in enumerate(header) if name}
    holdings = []
    for r in rows[header_idx + 1:]:
        if not r or col.get("Ticker") is None or not r[col["Ticker"]]:
            continue
        weight = r[col["Weight"]] if col.get("Weight") is not None else None
        if weight is None:
            continue
        holdings.append({
            "symbol":     str(r[col["Ticker"]]).strip(),
            "name":       str(r[col.get("Name", 0)] or "").strip(),
            "weight_pct": float(weight),
            "country":    None,
        })
    return holdings or None

def _fetch_stockanalysis_holdings(ticker):
    """
    Fallback holdings source: stockanalysis.com's server-rendered holdings
    table (same site already used for the SPCX free-float cross-check).
    Only symbol/name/weight are available here — no per-holding country.
    """
    import pandas as pd
    url = f"https://stockanalysis.com/etf/{ticker.lower()}/holdings/"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    tables = pd.read_html(io.StringIO(resp.text))
    if not tables:
        return None
    df = tables[0]
    holdings = []
    for _, row in df.iterrows():
        symbol = str(row.get("Symbol", "")).strip()
        weight_col = "% Weight" if "% Weight" in df.columns else "Weight"
        try:
            weight = float(str(row.get(weight_col, "")).rstrip("%"))
        except ValueError:
            continue
        if not symbol or symbol.lower() == "nan":
            continue
        holdings.append({
            "symbol":     symbol,
            "name":       str(row.get("Name", "")).strip(),
            "weight_pct": weight,
            "country":    None,
        })
    return holdings or None

def fetch_etf_holdings(ticker):
    """
    Single source of truth for an ETF's current holdings (symbol, name,
    weight %, and — when available — per-holding country/location).
    Called by BOTH calc_acwi_country_weights() and calc_spy_top10() so a
    format change or outage in one data source can't silently diverge the
    two features — same principle as get_company_market_cap() for Mag7.

    Primary: the fund provider's own official daily "Data Download" file
    (iShares CSV for ACWI, State Street/SSGA xlsx for SPY). Fallback:
    stockanalysis.com's holdings table if the primary source is
    unreachable or its format changes — logged as a clear warning rather
    than failing silently, since the fallback lacks per-holding country
    data (see calc_acwi_country_weights for how that gap is handled).
    """
    cfg = ETF_HOLDINGS_SOURCES.get(ticker)
    if not cfg:
        raise ValueError(f"No holdings source configured for {ticker}")

    browser_ua = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
    try:
        if cfg["primary"] == "ishares":
            resp = requests.get(cfg["ishares_url"], params=cfg["ishares_params"],
                                 headers={"User-Agent": browser_ua}, timeout=20)
            resp.raise_for_status()
            stripped = resp.text.lstrip()
            if stripped.startswith("<!DOCTYPE") or stripped.startswith("<html"):
                raise ValueError("ishares.com returned an HTML page instead of the holdings "
                                  "CSV (likely bot-protection or a changed download URL)")
            holdings = _parse_ishares_csv(resp.text)
            if not holdings:
                raise ValueError("ishares.com CSV did not parse into any holdings rows "
                                  "(format may have changed)")
            print(f"  ✓ {ticker} holdings from ishares.com ({len(holdings)} rows)")
            return {"holdings": holdings, "source": "ishares"}

        elif cfg["primary"] == "ssga":
            resp = requests.get(cfg["ssga_url"], headers={"User-Agent": browser_ua}, timeout=20)
            resp.raise_for_status()
            if not resp.content.startswith(b"PK"):
                raise ValueError("ssga.com did not return a valid xlsx file "
                                  "(format may have changed)")
            holdings = _parse_ssga_xlsx(resp.content)
            if not holdings:
                raise ValueError("ssga.com xlsx did not parse into any holdings rows "
                                  "(format may have changed)")
            print(f"  ✓ {ticker} holdings from ssga.com ({len(holdings)} rows)")
            return {"holdings": holdings, "source": "ssga"}
    except Exception as e:
        print(f"  ⚠ {ticker} holdings: official source failed ({e}) — falling back to stockanalysis.com")

    try:
        holdings = _fetch_stockanalysis_holdings(ticker)
        if not holdings:
            raise ValueError("no rows parsed")
        print(f"  ✓ {ticker} holdings from stockanalysis.com fallback ({len(holdings)} rows, no country data)")
        return {"holdings": holdings, "source": "stockanalysis"}
    except Exception as e:
        print(f"  ✗ {ticker} holdings: fallback also failed ({e})")
        return {"holdings": [], "source": None}

_country_lookup_cache = {}

# stockanalysis.com prefixes foreign holdings as "EXCHANGE: LOCALSYMBOL"
# (e.g. "TPE: 2330", "KRX: 005930") instead of a plain Yahoo Finance ticker.
# Without translating these, yfinance can't resolve the symbol at all, so
# every non-US large-cap in the fallback's top holdings (Taiwan Semi,
# Samsung, ASML, ...) would silently fail lookup and get dumped into
# "Other / unclassified" despite the country being obvious from the prefix.
_STOCKANALYSIS_EXCHANGE_TO_YF_SUFFIX = {
    "TPE": ".TW", "KRX": ".KS", "HKG": ".HK", "TYO": ".T", "LON": ".L",
    "PAR": ".PA", "AMS": ".AS", "ETR": ".DE", "FRA": ".F", "SWX": ".SW",
    "ASX": ".AX", "TSE": ".TO", "BSE": ".BO", "NSE": ".NS", "SHA": ".SS",
    "SHE": ".SZ", "SGX": ".SI", "BME": ".MC", "MIL": ".MI", "STO": ".ST",
    "CPH": ".CO", "OSL": ".OL", "HEL": ".HE", "BRU": ".BR", "LIS": ".LS",
    "JSE": ".JO", "MEX": ".MX", "SAO": ".SA", "IDX": ".JK", "SET": ".BK",
    "KLS": ".KL",
}

# Same exchange codes as above, mapped straight to country instead of a
# yfinance suffix. Checked first in _lookup_country() because it's
# deterministic and free — the exchange itself already tells us the
# country, so there's no need to burn a network round-trip (and risk
# yfinance's per-symbol rate limiting) on the ~100 foreign large-caps that
# make up most of the fallback's top holdings by weight. yfinance is only
# consulted for symbols with no "EXCHANGE:" prefix (plain US-listed
# tickers and ADRs of foreign companies).
_STOCKANALYSIS_EXCHANGE_TO_COUNTRY = {
    "TPE": "Taiwan", "KRX": "South Korea", "HKG": "Hong Kong", "TYO": "Japan",
    "LON": "United Kingdom", "PAR": "France", "AMS": "Netherlands",
    "ETR": "Germany", "FRA": "Germany", "SWX": "Switzerland", "ASX": "Australia",
    "TSE": "Canada", "BSE": "India", "NSE": "India", "SHA": "China",
    "SHE": "China", "SGX": "Singapore", "BME": "Spain", "MIL": "Italy",
    "STO": "Sweden", "CPH": "Denmark", "OSL": "Norway", "HEL": "Finland",
    "BRU": "Belgium", "LIS": "Portugal", "JSE": "South Africa", "MEX": "Mexico",
    "SAO": "Brazil", "IDX": "Indonesia", "SET": "Thailand", "KLS": "Malaysia",
}

def _normalize_yf_symbol(symbol):
    """Translate a "EXCHANGE: LOCALSYMBOL" fallback symbol into a plain
    Yahoo Finance ticker (e.g. "TPE: 2330" -> "2330.TW"). Returns the
    symbol unchanged if it doesn't use that format or the exchange isn't
    in the map."""
    if ":" not in symbol:
        return symbol
    exch, _, local = symbol.partition(":")
    suffix = _STOCKANALYSIS_EXCHANGE_TO_YF_SUFFIX.get(exch.strip())
    return f"{local.strip()}{suffix}" if suffix else symbol

def _lookup_country(symbol):
    """Country lookup for one fallback-mode holding, used only in
    calc_acwi_country_weights()'s degraded fallback path (see there).
    Tries the deterministic "EXCHANGE:" prefix map first, falling back to
    a best-effort yfinance lookup for plain-ticker symbols (US-listed
    stocks and ADRs of foreign companies)."""
    if symbol in _country_lookup_cache:
        return _country_lookup_cache[symbol]
    if ":" in symbol:
        exch, _, _ = symbol.partition(":")
        mapped = _STOCKANALYSIS_EXCHANGE_TO_COUNTRY.get(exch.strip())
        if mapped:
            _country_lookup_cache[symbol] = mapped
            return mapped
    try:
        country = yf.Ticker(_normalize_yf_symbol(symbol)).info.get("country")
    except Exception:
        country = None
    _country_lookup_cache[symbol] = country
    return country

ACWI_TOP_HOLDINGS_PER_COUNTRY = 10
# Words dropped when matching share classes / lines of one company in the
# iShares names ("ALPHABET CLASS A" / "CLASS C", Chinese "A" / "H" lines,
# "PETROLEO BRASILEIRO PREF SA" / "... SA PETROBRAS", "SAMSUNG ELECTRONICS
# LTD" / "... NON VOTING PRE"). See _acwi_company_key().
_ACWI_NAME_NOISE = {"CLASS", "CL", "A", "B", "C", "H", "N", "SA", "AG", "NV",
                    "PLC", "LTD", "INC", "CORP", "CO", "PREF", "PRF", "PRE",
                    "NON", "VOTING", "VOTE", "SH", "ADR"}

def _acwi_company_key(name):
    return " ".join(w for w in name.upper().split() if w not in _ACWI_NAME_NOISE)

def _acwi_display_name(name):
    """Drop trailing class / legal-form words for display ("SIEMENS N AG"
    → "SIEMENS", "META PLATFORMS CLASS A" → "META PLATFORMS")."""
    words = name.split()
    while len(words) > 1 and words[-1].upper() in _ACWI_NAME_NOISE | {"PS", "PAR", "INC."}:
        words.pop()
    if len(words) > 1 and words[-1].upper() == "CLASS":
        words.pop()
    return " ".join(words)

def _acwi_merge_prefix_keys(names):
    """Merge lines whose key is the other's leading words (min. 2 words),
    e.g. "PETROLEO BRASILEIRO" into "PETROLEO BRASILEIRO PETROBRAS".
    Within one country only."""
    keys = sorted(names, key=lambda k: len(k.split()))
    for short in keys:
        if short not in names or len(short.split()) < 2:
            continue
        for long_ in keys:
            if long_ != short and long_ in names and long_.startswith(short + " "):
                a, b = names.pop(short), names[long_]
                if a["v"] > b["v"]:
                    b["name"], b["symbol"], b["sector"] = a["name"], a["symbol"], a["sector"]
                b["v"] += a["v"]
                break
    return names

def _acwi_top_holdings_by_country(holdings, top_n=ACWI_TOP_HOLDINGS_PER_COUNTRY):
    """
    Largest stocks per country from the iShares ACWI holdings (equity rows
    only — cash, FX and futures are dropped), for the country drill-down of
    the World Market Cap donut. Share classes / lines of one company are
    merged by a name heuristic (_acwi_company_key, prefix merge). Weights are computed from market value (the CSV's weight
    column has only 2 decimals, too coarse for small EM names):
    `pctOfCountry` = share of the country's equity holdings, `pctOfAcwi` =
    share of all ACWI equity holdings. Returns {country: {"nHoldings": n,
    "topHoldings": [...]}}.
    """
    eq = [h for h in holdings
          if (h.get("asset_class") or "Equity") == "Equity" and h.get("country")
          and h["country"] != "-"]
    use_mv = all(h.get("market_value") is not None for h in eq)
    val = (lambda h: h["market_value"]) if use_mv else (lambda h: h["weight_pct"])
    total_all = sum(val(h) for h in eq) or 1.0

    by_country = {}
    for h in eq:
        country = "South Korea" if h["country"] == "Korea (South)" else h["country"]
        names = by_country.setdefault(country, {})
        key = _acwi_company_key(h["name"] or "") or h["symbol"]
        e = names.get(key)
        if e is None:
            e = names[key] = {"name": h["name"] or h["symbol"], "symbol": h["symbol"],
                              "sector": h.get("sector"), "v": 0.0, "top": 0.0}
        e["v"] += val(h)
        if val(h) > e["top"]:   # display name / symbol of the largest line
            e["name"], e["symbol"], e["sector"], e["top"] = (
                h["name"] or h["symbol"], h["symbol"], h.get("sector"), val(h))

    out = {}
    for country, names in by_country.items():
        _acwi_merge_prefix_keys(names)
        total_c = sum(e["v"] for e in names.values()) or 1.0
        ranked = sorted(names.values(), key=lambda e: e["v"], reverse=True)[:top_n]
        out[country] = {
            "nHoldings": len(names),
            "topHoldings": [{
                "name":         _acwi_display_name(e["name"]),
                "symbol":       e["symbol"],
                "sector":       e["sector"],
                "pctOfCountry": round(e["v"] / total_c * 100, 2),
                "pctOfAcwi":    round(e["v"] / total_all * 100, 3),
            } for e in ranked],
        }
    return out

def calc_acwi_country_weights():
    """
    MSCI ACWI country weights, recomputed every run from the iShares ACWI
    ETF's live daily holdings file (fetch_etf_holdings) instead of a
    static table. The file lists individual securities, not countries
    directly, so weights are aggregated here by each holding's Location
    field. See ACWI_METHODOLOGY_NOTE for why this is the real MSCI
    free-float methodology, not an approximation, in the primary
    (ishares.com) path.

    Degraded fallback: if ishares.com is unreachable and fetch_etf_holdings
    falls back to stockanalysis.com, that source has no per-holding
    country field, so country is instead inferred per-ticker via
    yfinance's `country` field for the top ACWI_FALLBACK_COUNTRY_TOP_N
    holdings by weight (covers the large-cap bulk of the index); the
    remaining tail — plus any ticker whose country can't be resolved — is
    bucketed into "Other / unclassified". This is clearly flagged via the
    returned "source" field so callers/UI can label it as an approximation.
    """
    data = fetch_etf_holdings("ACWI")
    holdings = data["holdings"]
    if not holdings:
        return {"asOf": None, "source": None, "countries": [], "note": ACWI_METHODOLOGY_NOTE}

    totals = {}
    if data["source"] == "ishares":
        for h in holdings:
            country = h.get("country") or "Other"
            # iShares' Location field spells this "Korea (South)"; the
            # dashboard's country flag/region tables elsewhere use "South
            # Korea", so normalize to keep the two in sync.
            if country == "Korea (South)":
                country = "South Korea"
            totals[country] = totals.get(country, 0.0) + h["weight_pct"]
    else:
        ranked = sorted(holdings, key=lambda h: h["weight_pct"], reverse=True)
        top = ranked[:ACWI_FALLBACK_COUNTRY_TOP_N]
        classified_weight = 0.0
        for h in top:
            country = _lookup_country(h["symbol"])
            key = country or "Other / unclassified"
            totals[key] = totals.get(key, 0.0) + h["weight_pct"]
            if country:
                classified_weight += h["weight_pct"]
        tail_weight = sum(h["weight_pct"] for h in ranked[ACWI_FALLBACK_COUNTRY_TOP_N:])
        if tail_weight:
            totals["Other / unclassified"] = totals.get("Other / unclassified", 0.0) + tail_weight
        print(f"  ⚠ ACWI country weights: fallback mode classified {classified_weight:.1f}pt "
              f"across {len(top)} top holdings by weight; rest bucketed as unclassified")

    total_pct = sum(totals.values()) or 1.0
    countries = sorted(
        ({"name": name, "pct": round(w / total_pct * 100, 2)} for name, w in totals.items()),
        key=lambda c: c["pct"], reverse=True,
    )
    if data["source"] == "ishares":
        tops = _acwi_top_holdings_by_country(holdings)
        for c in countries:
            if c["name"] in tops:
                c.update(tops[c["name"]])
    return {
        "asOf":      datetime.now().strftime("%Y-%m-%d"),
        "source":    data["source"],
        "countries": countries,
        "note":      ACWI_METHODOLOGY_NOTE,
    }

def _normalize_spy_yf_symbol(symbol):
    """SSGA's SPY holdings file uses dots for dual-class tickers (e.g.
    "BRK.B", "BF.B") where Yahoo Finance expects a dash ("BRK-B", "BF-B")."""
    return symbol.replace(".", "-")

def calc_spy_top10_history_approx(all_holdings, years=SPY_TOP10_HISTORY_YEARS, top_n=SPY_TOP10_N):
    """
    Reconstructs ~`years` years of "top-N by market cap, as a share of the
    total" history — using whichever names were ACTUALLY the largest at each
    past date, not today's top 10 held fixed (see
    SPY_TOP10_HISTORY_METHODOLOGY_NOTE for the caveats this still involves).

    Universe: TODAY's ~500 SPY constituents (all of `all_holdings`, not just
    the top 10) — the best available proxy for the S&P 500's historical
    membership, since a free historical index-composition dataset doesn't
    exist. This means a company that has since been removed from the index
    (bankruptcy, M&A, relegation) isn't counted, even if it was genuinely
    top-10 at some past date — a survivorship-bias caveat, disclosed
    alongside the others in SPY_TOP10_HISTORY_METHODOLOGY_NOTE.

    Per-company market cap at date t is approximated as proportional to
    weight_i(today) * Close_i(t) / Close_i(today) — i.e. today's known
    weight (a proxy for today's market cap) scaled by that company's own
    price move since — which assumes a roughly-constant share count
    (ignores buybacks/issuance). The unknown absolute scale (today's total
    S&P 500 market cap) cancels out entirely since we only ever use it as
    top-N-sum / all-sum, so it's never needed. A company with no price data
    at t (e.g. it IPO'd after t) is simply excluded from that date's ranking
    and total — the correct treatment, since it wasn't investable then.

    Returns [{"date": "YYYY-MM-DD", "weight_pct": float}, ...] monthly points,
    oldest first, or [] if the fetch fails.
    """
    import pandas as pd

    if not all_holdings:
        return []
    # "-" is SSGA's placeholder row for the fund's cash/USD position, not a
    # stock; drop it before it reaches yfinance.
    entries = [h for h in all_holdings if h["symbol"] and h["symbol"] != "-"]
    weight_today = {h["symbol"]: h["weight_pct"] for h in entries}
    yf_symbols = {h["symbol"]: _normalize_spy_yf_symbol(h["symbol"]) for h in entries}
    tickers = sorted(set(yf_symbols.values()))

    try:
        df = yf.download(tickers, period=f"{years}y", interval="1mo",
                         progress=False, auto_adjust=True, group_by="ticker")
        closes = pd.DataFrame({
            t: df[t]["Close"] for t in tickers if t in df.columns.get_level_values(0)
        })
    except Exception as e:
        print(f"  ⚠ SPY top10 history fetch failed: {e}")
        return []

    closes = closes.dropna(how="all").ffill()
    if closes.empty:
        return []
    today_row = closes.iloc[-1]

    symbols = [s for s in weight_today if yf_symbols[s] in closes.columns]
    if len(symbols) < top_n:
        return []

    points = []
    for ts, row in closes.iterrows():
        caps = {}
        for s in symbols:
            yfs = yf_symbols[s]
            p_today, p_t = today_row[yfs], row[yfs]
            if pd.isna(p_today) or pd.isna(p_t) or p_today == 0:
                continue
            caps[s] = weight_today[s] * (float(p_t) / float(p_today))
        if len(caps) < top_n:
            continue
        total_cap = sum(caps.values())
        if total_cap == 0:
            continue
        top_cap = sum(sorted(caps.values(), reverse=True)[:top_n])
        points.append({"date": ts.strftime("%Y-%m-%d"), "weight_pct": round(top_cap / total_cap * 100, 2)})
    return points

def calc_spy_top10():
    """
    S&P 500 top 10 holdings by weight, from SPY's live daily holdings file
    (fetch_etf_holdings) instead of a static list. Also attaches a several-
    years-long "combined weight over time" series so the Long Term Summary
    tab can chart the trend, not just a single instant — see
    calc_spy_top10_history_approx() for how that series is (approximately)
    reconstructed, since the true historical top-10 composition isn't a
    freely available dataset.
    """
    data = fetch_etf_holdings("SPY")
    holdings = data["holdings"]
    if not holdings:
        return {"asOf": None, "source": None, "top10": [], "history": [],
                "historyNote": SPY_TOP10_HISTORY_METHODOLOGY_NOTE}

    ranked = sorted(holdings, key=lambda h: h["weight_pct"], reverse=True)[:SPY_TOP10_N]
    top10 = [
        {"rank": i + 1, "symbol": h["symbol"], "name": h["name"], "weight_pct": round(h["weight_pct"], 2)}
        for i, h in enumerate(ranked)
    ]

    today = datetime.now().strftime("%Y-%m-%d")
    history = calc_spy_top10_history_approx(holdings)

    return {
        "asOf": today, "source": data["source"], "top10": top10,
        "history": history, "historyNote": SPY_TOP10_HISTORY_METHODOLOGY_NOTE,
    }

def calc_factor_vs_capweighted(factor_ticker, cap_weighted_ticker, note):
    """
    Relative performance of a factor ETF vs its cap-weighted MSCI World
    parent, as a cumulative ratio rebased to 100 at the first month both
    ETFs have data for. Shared by World Value (IWVL) and World Quality
    (IWQU) — same fund family, same cap-weighted benchmark (SWDA).

    Unlike calc_spy_top10_history_approx() (which reconstructs an
    approximation from today's holdings + price history because no direct
    historical series exists), both legs here are live ETF prices — no
    approximation needed, just factor/cap-weighted month by month. Both are
    USD share classes, so the ratio needs no FX conversion (a currency
    mismatch would cancel out in a ratio anyway, but same-currency legs
    avoid ever having to explain that).

    Returns {"asOf", "factorTicker", "capWeightedTicker", "history": [...],
    "note"}, or an empty history if either ETF's fetch fails.
    """
    factor_series = fetch_monthly_max(factor_ticker)
    cap_series    = fetch_monthly_max(cap_weighted_ticker)
    if not factor_series or not cap_series:
        return {"asOf": None, "factorTicker": factor_ticker,
                "capWeightedTicker": cap_weighted_ticker, "history": [],
                "note": note}

    cap_by_month = {
        datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m"): px
        for ts, px in cap_series
    }

    points = []
    ratio0 = None
    for ts, f_px in factor_series:
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        c_px = cap_by_month.get(dt.strftime("%Y-%m"))
        if not c_px:
            continue
        ratio = f_px / c_px
        if ratio0 is None:
            ratio0 = ratio
        points.append({"date": dt.strftime("%Y-%m-%d"), "ratio_rebased": round(ratio / ratio0 * 100, 2)})

    return {
        "asOf": points[-1]["date"] if points else None,
        "factorTicker": factor_ticker,
        "capWeightedTicker": cap_weighted_ticker,
        "history": points,
        "note": note,
    }

def calc_world_value_vs_capweighted():
    return calc_factor_vs_capweighted(WORLD_VALUE_TICKER, WORLD_CAPWEIGHTED_TICKER, WORLD_VALUE_METHODOLOGY_NOTE)

def calc_world_quality_vs_capweighted():
    return calc_factor_vs_capweighted(WORLD_QUALITY_TICKER, WORLD_CAPWEIGHTED_TICKER, WORLD_QUALITY_METHODOLOGY_NOTE)

def calc_world_smallcap_vs_capweighted():
    return calc_factor_vs_capweighted(WORLD_SMALLCAP_TICKER, WORLD_CAPWEIGHTED_TICKER, WORLD_SMALLCAP_METHODOLOGY_NOTE)

def calc_mag7_cap_weighted(member_series, fx_data):
    """
    Cap-weighted Mag7 YTD/52W performance, replacing the MAGS ETF's
    equal-weighting for the primary dashboard metric.

    - Weights = live market cap per member / sum(live market caps), fetched
      fresh every run (not a fixed baseline).
    - Each member's CHF return series is built the same way as
      calc_chf_returns() (return vs. last close before YTD_START, converted
      via the same FX series used elsewhere on the dashboard).
    - The weighted index return at each week = sum(weight_i * return_i).
      Weights are held constant across the lookback window — yfinance
      doesn't expose historical share counts, so this is the standard
      "current-weight" approximation, not a true historically-reconstituted
      cap-weighted index.
    - Does NOT include SpaceX: SpaceX is not a historical Magnificent 7
      constituent (the traditional 7 are Apple, Microsoft, Alphabet, Amazon,
      Nvidia, Meta, Tesla). It stays only in the separate MAG7_BASELINE /
      calc_mag7() world-market-cap section, which is unrelated to this
      YTD-tab metric.

    member_series: dict {ticker: [(ts, price), ...]} in USD, daily — the
                    same series already fetched for SUB_MARKETS["Magnificent 7"].
    fx_data:       dict {ccy: [(ts, fx), ...] or None} — same as used by
                    calc_chf_returns() elsewhere in this file.
    Returns None if too few members have both price data and a live market cap.
    """
    members = SUB_MARKETS["Magnificent 7"]  # [(name, ticker, ccy), ...]
    cutoff = int(YTD_START.timestamp())

    caps = {}
    for _, ticker, _ in members:
        cap = get_company_market_cap(ticker)
        if cap:
            caps[ticker] = cap
    missing_caps = [t for _, t, _ in members if t not in caps]
    if missing_caps:
        print(f"  ⚠ Mag7 cap-weighted: no live market cap for {missing_caps}, excluding from weights")

    def _combine(fx_data):
        member_returns = []  # (weight, [(ts, ret_pct), ...])
        for _, ticker, ccy in members:
            series = member_series.get(ticker)
            cap = caps.get(ticker)
            if not series or not cap:
                continue
            fx_series = fx_data.get(ccy) if ccy != "CHF" else None
            before = [(t, c) for t, c in series if t < cutoff]
            start_ts, start_px = before[-1] if before else series[0]
            start_fx = closest_fx(fx_series, start_ts) if fx_series else 1.0
            start_chf = start_px * start_fx
            if not start_chf:
                continue
            rets = []
            for ts, px in series:
                fx = closest_fx(fx_series, ts) if fx_series else 1.0
                rets.append((ts, (px * fx / start_chf - 1) * 100))
            member_returns.append((ticker, cap, rets))

        if not member_returns:
            return None

        total_cap = sum(cap for _, cap, _ in member_returns)
        weighted = [(ticker, cap / total_cap, rets) for ticker, cap, rets in member_returns]

        # Combine into one weighted series. All members were batch-downloaded
        # together (single yf.download call per SUB_MARKETS group), so their
        # daily timestamps line up positionally; align on the shortest series
        # as a safety margin.
        length = min(len(rets) for _, _, rets in weighted)
        combined = []
        for i in range(length):
            ts = weighted[0][2][i][0]
            val = sum(w * rets[i][1] for _, w, rets in weighted)
            combined.append((ts, val))

        ytd     = combined[-1][1]
        w52Low  = min(v for _, v in combined)
        w52High = max(v for _, v in combined)

        curr_ts = combined[-1][0]
        thirty_days_ago = curr_ts - 30 * 24 * 3600
        before_30d = [(t, v) for t, v in combined if t <= thirty_days_ago]
        if before_30d:
            v_30d = before_30d[-1][1]
            l30d = round(((1 + ytd / 100) / (1 + v_30d / 100) - 1) * 100, 2)
        else:
            l30d = None

        return {
            "ytd":     round(ytd, 2),
            "w52Low":  round(w52Low, 2),
            "w52High": round(w52High, 2),
            "l30d":    l30d,
            "weights": {ticker: round(w * 100, 1) for ticker, w, _ in weighted},
        }

    result = _combine(fx_data)
    if result:
        # same weights, no FX: the members are US stocks, local = USD
        # (YTD Dashboard CHF / Local toggle)
        loc = _combine({**fx_data, "USD": None})
        if loc:
            result["local"] = {k: loc[k] for k in ("ytd", "w52Low", "w52High", "l30d")}
            result["local"]["ccy"] = "USD"
    return result

def fix_unrecorded_splits(series, ticker=""):
    """
    Yahoo sometimes applies a share split to the price but not to the history
    (and records no split event), so auto_adjust cannot repair it, e.g.
    CSH2.L fell from 125,770 to 503.4 (/250) on 2026-10-27. A 10x or larger
    step between consecutive points whose ratio is within 5% of an integer is
    treated as a split (or reverse split) and the earlier points are rescaled.
    """
    if not series or len(series) < 2:
        return series
    factors = [1.0] * len(series)   # cumulative factor applied to each point
    for i in range(len(series) - 1, 0, -1):
        prev, cur = series[i - 1][1], series[i][1]
        if prev <= 0 or cur <= 0:
            continue
        r = prev / cur if prev > cur else cur / prev
        k = round(r)
        if r >= 10 and abs(r - k) / k <= 0.05:
            f = 1.0 / k if prev > cur else float(k)
            print(f"  ⚠ {ticker}: unrecorded {k}:1 "
                  f"{'split' if prev > cur else 'reverse split'} at "
                  f"{datetime.fromtimestamp(series[i][0]):%Y-%m-%d}, history rescaled")
            for j in range(i):
                factors[j] *= f
    return [(t, c * factors[n]) for n, (t, c) in enumerate(series)]

def fetch_monthly_max(ticker, auto_adjust=True):
    """Download full available monthly history for long-term return calculations."""
    try:
        df = yf.download(ticker, period="max", interval="1mo",
                         progress=False, auto_adjust=auto_adjust)
        if df.empty:
            return None
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)
        closes = df["Close"].dropna()
        series = [(int(ts.timestamp()), float(c)) for ts, c in closes.items()]
        series = fix_unrecorded_splits(series, ticker)
        return series if len(series) >= 12 else None
    except Exception:
        return None

def fetch_month_end_closes(ticker):
    """
    {YYYY-MM: last daily close of the month}, unadjusted, full history.
    Used where the monthly (interval="1mo") feed is shorter than the daily
    one: Yahoo's monthly ^GSPC starts in 1985, its daily series in 1927.
    Returns {} on failure.
    """
    try:
        df = yf.download(ticker, period="max", interval="1d",
                         progress=False, auto_adjust=False)
        if df.empty:
            return {}
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)
        closes = df["Close"].dropna()
        return {m: float(v) for m, v in closes.groupby(closes.index.strftime("%Y-%m")).last().items()}
    except Exception:
        return {}

def build_chf_monthly(etf_series, fx_monthly):
    """Zip ETF monthly closes with FX, return list of (ts, chf_price)."""
    if fx_monthly is None:
        return etf_series   # already CHF
    result = []
    for ts, price in etf_series:
        fx = min(fx_monthly, key=lambda x: abs(x[0] - ts))[1]
        result.append((ts, price * fx))
    return result

def annualized_return(chf_series, years):
    """
    Annualized CHF return over the last `years` years.
    Uses the last FULLY COMPLETED month-end to avoid partial-month distortion
    (e.g. if today is June 2, the June bar is excluded and May is used as end point).
    Returns None if insufficient history.
    """
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    # Last completed month-end: first day of current month minus 1 second
    last_complete_month = datetime(now.year, now.month, 1, tzinfo=timezone.utc).timestamp() - 1

    # Find the latest data point that is <= last completed month-end
    completed = [(t, v) for t, v in chf_series if t <= last_complete_month]
    if not completed:
        completed = chf_series  # fallback: use all data
    end_ts, end_price = completed[-1]

    target_ts = end_ts - int(years * 365.25 * 24 * 3600)
    idx = min(range(len(completed)), key=lambda i: abs(completed[i][0] - target_ts))
    actual_years = (end_ts - completed[idx][0]) / (365.25 * 24 * 3600)
    if actual_years < years * 0.95:   # require ≥95% coverage to avoid anchoring to outlier dates
        return None
    start_price = completed[idx][1]
    ann = (end_price / start_price) ** (1 / actual_years) - 1
    return round(ann * 100, 2)

def _last_expected_session():
    """Date of the latest weekday whose session should already have a daily bar
    (today from 18:00 UTC, otherwise the previous weekday)."""
    now = datetime.now(timezone.utc)
    d = now.date() if now.hour >= 18 else now.date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d

def fill_missing_last_close(series, ticker):
    """Append Yahoo's last market price when the latest daily close is missing.

    Found 2026-12-20: on Saturday 19 Dec almost every European ETF (.L, .SW,
    .DE, .AS) had NaN as its daily close of Friday 18 Dec, although the quote
    itself (regularMarketPrice / regularMarketTime) was there. Those rows
    stayed on 17 Dec while USDCHF and the US ETFs were on the 18th. The price
    is only added for a weekday AFTER the last close in the series, so a real
    close is never replaced, and a holiday (older quote) changes nothing.
    One extra request per ticker, only for tickers that look late."""
    if not series:
        return series
    last_date = datetime.fromtimestamp(series[-1][0], timezone.utc).date()
    if last_date >= _last_expected_session():
        return series
    try:
        tk = yf.Ticker(ticker)
        tk.history(period="5d", interval="1d")
        meta  = tk.history_metadata or {}
        price = meta.get("regularMarketPrice")
        mtime = meta.get("regularMarketTime")
        if not price or not mtime:
            return series
        # trading date on the exchange's own clock; bars are stamped 00:00 UTC
        quote_date = datetime.fromtimestamp(
            int(mtime) + int(meta.get("gmtoffset") or 0), timezone.utc).date()
        if quote_date <= last_date or quote_date.weekday() >= 5:
            return series
        ts = int(datetime(quote_date.year, quote_date.month, quote_date.day,
                          tzinfo=timezone.utc).timestamp())
        print(f"\n  ⚠ {ticker}: no daily close for {quote_date} — using last market price {price}",
              end="", flush=True)
        return series + [(ts, float(price))]
    except Exception:
        return series

def fetch_weekly(ticker):
    """Lädt 1 Jahr Tagesschlusskurse. Gibt Liste [(timestamp_int, close_float)] zurück.

    Daily, not weekly (changed 2026-11-07): Yahoo stamps a weekly bar with its
    Monday but gives it the week's LAST close, so the "last bar before 1 Jan"
    carried the first trading day of the new year (2 Jan 2026) and every YTD
    figure skipped that day (EEM: 9.8 % instead of 12.3 %). The last weekly FX
    close was also stale (USDCHF 0.820 vs 0.815 daily). The function name is
    kept for its callers."""
    try:
        df = yf.download(ticker, period="1y", interval="1d",
                         progress=False, auto_adjust=True)
        if df.empty:
            return None
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)
        closes = df["Close"].dropna()
        result = fix_unrecorded_splits(fill_missing_last_close(
            [(int(ts.timestamp()), float(c)) for ts, c in closes.items()], ticker), ticker)
        return result if len(result) >= 10 else None
    except Exception:
        return None

def fetch_live_float_cap(ticker):
    """
    Holt Preis + Aktienzahlen direkt via Ticker.info, statt über die Kurshistorie
    zu skalieren. Für sehr frische IPOs (z.B. SPCX), deren 1y/Wochen-Serie noch
    zu wenige Datenpunkte hat (fetch_weekly() verlangt >=10) und die ohnehin
    keinen validen Vor-IPO-Referenzpreis für die Q1-2026-Baseline haben.
    Gibt None zurück, wenn eines der benötigten Felder fehlt.

    SPCX-specific cross-check (added 2026-07-22): yfinance's `sharesOutstanding`
    field undercounts SPCX's real share count (~7.57B vs. the actual ~13.17B
    confirmed against stockanalysis.com/CNBC on 2026-07-22) — SpaceX has
    multiple share classes and this field appears to only tally one of them.
    yfinance's own `marketCap` and `impliedSharesOutstanding` fields are
    computed from the full share count and do match external sources, so we
    cross-check price × sharesOutstanding against the reported marketCap and,
    on a large mismatch, use impliedSharesOutstanding instead — logging a
    warning rather than silently using a number we know is likely wrong. This
    check is intentionally limited to fresh IPOs (SPCX, ANT, via the
    `live_float` baseline flag),
    not applied to the other Mag7 tickers, whose yfinance data has been
    stable for years.

    Same undercount bug also affects `floatShares` (added 2026-07-22): SPCX's
    reported floatShares is roughly half of what the lock-up unlock schedule
    implies should be free-floating by now (SPCX_UNLOCK_SCHEDULE, see its
    definition) — so for SPCX (and ANT, FLOAT_UNLOCK_SCHEDULES) we anchor on
    the schedule-derived share count
    instead when yfinance's figure diverges from it by more than 15%. The
    schedule itself grows over time as lock-up tranches release, which is
    the correct behaviour going forward (unlike the old fixed IPO-size
    anchor this replaced, which went stale once the 2026-08-04 lock-up
    expiry started legitimately releasing more shares).
    """
    try:
        info = yf.Ticker(ticker).info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        float_shares = info.get("floatShares")
        total_shares = info.get("sharesOutstanding")
        if not price or not float_shares or not total_shares:
            return None

        market_cap_reported = info.get("marketCap")
        if market_cap_reported:
            naive_cap = price * total_shares
            discrepancy = abs(naive_cap - market_cap_reported) / market_cap_reported
            if discrepancy > 0.15:
                implied_shares = info.get("impliedSharesOutstanding") or (market_cap_reported / price)
                print(f"  ⚠ {ticker}: yfinance sharesOutstanding ({total_shares:,}) looks incomplete "
                      f"(price x shares = ${naive_cap/1e12:.2f}T vs. reported marketCap "
                      f"${market_cap_reported/1e12:.2f}T) — using impliedSharesOutstanding "
                      f"({implied_shares:,.0f}) instead.")
                total_shares = implied_shares

        if ticker in FLOAT_UNLOCK_SCHEDULES:
            scheduled_pct    = scheduled_float_pct(ticker)
            scheduled_shares = total_shares * scheduled_pct / 100
            discrepancy = abs(float_shares - scheduled_shares) / scheduled_shares
            if discrepancy > 0.15:
                print(f"  ⚠ {ticker}: yfinance floatShares ({float_shares:,}) looks incomplete "
                      f"(~{float_shares / scheduled_shares * 100:.0f}% of the {scheduled_pct:.1f}% "
                      f"free float ({scheduled_shares:,.0f} shares) implied by the IPO lock-up "
                      f"unlock schedule as of today) — using the schedule-derived figure instead.")
                float_shares = scheduled_shares

        return {
            "price":          price,
            "float_cap_t":    price * float_shares / 1e12,
            "total_cap_t":    price * total_shares / 1e12,
            "free_float_pct": float_shares / total_shares * 100,
        }
    except Exception:
        return None

def closest_fx(fx_series, ts):
    """Gibt den FX-Kurs zurück, dessen Timestamp am nächsten zu ts liegt."""
    return min(fx_series, key=lambda x: abs(x[0] - ts))[1]

def calc_chf_returns(etf_series, fx_series, div_fx=None):
    """
    Berechnet YTD, 52W-Tief und 52W-Hoch in CHF.
    Referenzpunkt: letzter Tagesschluss VOR dem 1. Januar YTD_YEAR.
    fx_series = None bedeutet ETF ist bereits in CHF notiert.
    div_fx (optional, local-currency view): CHF value is divided by this
    local→CHF series, i.e. the result is in that local currency.
    """
    cutoff = int(YTD_START.timestamp())
    if div_fx:
        etf_series = [(t, c / closest_fx(div_fx, t)) for t, c in etf_series]

    # Letzter Datenpunkt vor Jahresanfang
    before = [(t, c) for t, c in etf_series if t < cutoff]
    if not before:
        before = [etf_series[0]]
    start_ts, start_etf = before[-1]

    start_fx  = closest_fx(fx_series, start_ts) if fx_series else 1.0
    start_chf = start_etf * start_fx

    # Alle wöchentlichen CHF-Renditen (vs. Jahresanfang)
    chf_returns = []
    for ts, etf_price in etf_series:
        fx = closest_fx(fx_series, ts) if fx_series else 1.0
        ret = (etf_price * fx / start_chf - 1) * 100
        chf_returns.append(round(ret, 2))

    curr_ts, curr_etf = etf_series[-1]
    curr_fx = closest_fx(fx_series, curr_ts) if fx_series else 1.0
    curr_chf = curr_etf * curr_fx
    ytd = round((curr_chf / start_chf - 1) * 100, 2)

    # 30-day return: find closest daily close ~30 days before current
    thirty_days_ago = curr_ts - 30 * 24 * 3600
    before_30d = [(t, c) for t, c in etf_series if t <= thirty_days_ago]
    if before_30d:
        ts_30d, etf_30d = before_30d[-1]
        fx_30d = closest_fx(fx_series, ts_30d) if fx_series else 1.0
        l30d = round((curr_chf / (etf_30d * fx_30d) - 1) * 100, 2)
    else:
        l30d = None

    return {
        "ytd":     ytd,
        "w52Low":  round(min(chf_returns), 2),
        "w52High": round(max(chf_returns), 2),
        "l30d":    l30d,
        "etfProxy": True,
    }

def build_local_fx(fx_data):
    """
    local→CHF daily series for every currency in LOCAL_CCY. USD / EUR / GBP
    come from fx_data; the others are crossed via USD: XXX→CHF = USDCHF /
    USDXXX (Yahoo "XXX=X" = units of XXX per USD).
    """
    out = {c: fx_data[c] for c in ("USD", "EUR", "GBP") if fx_data.get(c)}
    need = sorted({c for c in LOCAL_CCY.values() if c not in out and c != "CHF"})
    usd = fx_data.get("USD")
    if not need or not usd:
        return out
    raw = batch_fetch([(f"{c}=X", "USD") for c in need])
    for c in need:
        ser = raw.get(f"{c}=X")
        if not ser:
            print(f"  ⚠ FX {c}=X fehlt → keine Lokalwährung für {c}")
            continue
        out[c] = [(t, closest_fx(usd, t) / v) for t, v in ser if v]
    return out


def calc_local_view(name, quote_ccy, series, fx_data, local_fx):
    """Same stats as calc_chf_returns(), in the market's local currency."""
    if name in NO_LOCAL_VIEW:
        return None
    loc = LOCAL_CCY.get(name) or ("USD" if name in LOCAL_BASKETS else quote_ccy)
    if loc == quote_ccy:
        r = calc_chf_returns(series, None)
    elif loc == "CHF":
        r = calc_chf_returns(series, fx_data.get(quote_ccy))
    elif loc in local_fx:
        r = calc_chf_returns(series, fx_data.get(quote_ccy), div_fx=local_fx[loc])
    else:
        return None
    out = {k: r[k] for k in ("ytd", "w52Low", "w52High", "l30d")}
    out["ccy"] = loc
    if name in LOCAL_BASKETS:
        out["basket"] = True
    return out

# ── Batch-Download ───────────────────────────────────────────────────────────

def batch_fetch(tickers_ccys):
    """
    Holt alle Ticker in einem yfinance-Download (effizienter als einzeln).
    Gibt dict {ticker: [(ts, close), ...]} zurück.
    """
    unique = list({t for t, _ in tickers_ccys if t})
    if not unique:
        return {}

    print(f"  Lade {len(unique)} Ticker …", end=" ", flush=True)
    try:
        # daily closes, see fetch_weekly() for why not weekly bars
        df = yf.download(unique, period="1y", interval="1d",
                         progress=False, auto_adjust=True, group_by="ticker")
    except Exception as e:
        print(f"Fehler: {e}")
        return {}

    result = {}
    for ticker in unique:
        try:
            if len(unique) == 1:
                sub = df
            else:
                sub = df[ticker] if ticker in df.columns.get_level_values(0) else None
            if sub is None or sub.empty:
                continue
            closes = sub["Close"].dropna()
            series = [(int(ts.timestamp()), float(c)) for ts, c in closes.items()]
            series = fill_missing_last_close(series, ticker)
            series = fix_unrecorded_splits(series, ticker)
            if len(series) >= 10:
                result[ticker] = series
        except Exception:
            pass

    ok  = len(result)
    nok = len(unique) - ok
    print(f"OK {ok}/{len(unique)}" + (f"  ⚠ {nok} fehlgeschlagen" if nok else ""))
    return result

# ── Hauptprogramm ────────────────────────────────────────────────────────────

def main():
    print(f"\n{'='*60}")
    print(f"  Market Dashboard – Datenabruf  {datetime.now():%d.%m.%Y %H:%M}")
    print(f"{'='*60}\n")

    # 1) FX-Kurse
    print("[1] Wechselkurse (→ CHF)")
    fx_data = {}
    for ccy, fx_ticker in FX_TICKERS.items():
        print(f"  ↓ {fx_ticker} ({ccy}→CHF) …", end=" ", flush=True)
        series = fetch_weekly(fx_ticker)
        if series:
            fx_data[ccy] = series
            print("OK")
        else:
            print("fehlgeschlagen!")
    fx_data["CHF"] = None   # CHF→CHF = 1, kein Fetch nötig

    local_fx = build_local_fx(fx_data)
    missing_ccy = [c for c in ["USD","EUR","GBP"] if c not in fx_data]
    if missing_ccy:
        print(f"\n  ⚠ FX fehlt für: {missing_ccy}  →  betroffene Märkte werden übersprungen.\n")

    # 2) Hauptmärkte
    print("\n[2] Hauptmärkte (Batch-Download)")
    main_tickers = [(t, c) for _, t, c in MAIN_MARKETS if t]
    raw_main = batch_fetch(main_tickers)

    main_results = {}
    for name, ticker, ccy in MAIN_MARKETS:
        if not ticker:
            main_results[name] = {"error": "Kein ETF verfügbar"}
            continue
        if ccy not in fx_data and ccy is not None:
            main_results[name] = {"error": f"FX {ccy}→CHF nicht verfügbar"}
            continue
        series = raw_main.get(ticker)
        if not series:
            main_results[name] = {"error": f"Keine Daten ({ticker})"}
            continue
        try:
            main_results[name] = calc_chf_returns(series, fx_data.get(ccy))
            main_results[name]["ticker"] = ticker
            loc = calc_local_view(name, ccy, series, fx_data, local_fx)
            if loc:
                main_results[name]["local"] = loc
        except Exception as e:
            main_results[name] = {"error": str(e)}

    ok_count = sum(1 for v in main_results.values() if "ytd" in v)
    print(f"  → {ok_count}/{len(MAIN_MARKETS)} Märkte berechnet")

    # 3) Sub-market breakdowns
    sub_results = {}   # { "Emerging Market Equities": {"Taiwan": {...}, ...}, ... }
    sub_raw = {}        # { parent: {ticker: [(ts, price), ...]} } — kept for reuse below (Mag7 cap-weighting)
    for i, (parent, items) in enumerate(SUB_MARKETS.items(), start=3):
        print(f"\n[{i}] {parent} – sub-markets (Batch-Download)")
        tickers_ccys = [(t, c) for _, t, c in items if t]
        raw = batch_fetch(tickers_ccys)
        sub_raw[parent] = raw
        group = {}
        for name, ticker, ccy in items:
            series = raw.get(ticker)
            if not series:
                group[name] = {"error": f"No data ({ticker})"}
                continue
            try:
                group[name] = calc_chf_returns(series, fx_data.get(ccy))
                group[name]["ticker"] = ticker
                loc = calc_local_view(name, ccy, series, fx_data, local_fx)
                if loc:
                    group[name]["local"] = loc
            except Exception as e:
                group[name] = {"error": str(e)}
        ok = sum(1 for v in group.values() if "ytd" in v)
        print(f"  → {ok}/{len(items)} computed")
        if parent == "S&P 500 Sectors":
            add_spy_sector_weights(group)
        sub_results[parent] = group

    # 3b) Magnificent 7 – switch the main YTD-tab metric from MAGS' equal
    # weighting to cap-weighted (live weights), keeping equal-weight as a
    # secondary breadth indicator. Reuses the per-member series just fetched
    # above for the "Magnificent 7" sub-market breakdown.
    print(f"\n[3b] Magnificent 7 – cap-weighted YTD (live market-cap weights)")
    mag7_capw = calc_mag7_cap_weighted(sub_raw.get("Magnificent 7", {}), fx_data)
    if mag7_capw and "ytd" in main_results.get("Magnificent 7", {}):
        equal_weight = {k: main_results["Magnificent 7"][k] for k in ("ytd", "w52Low", "w52High", "l30d", "ticker")}
        equal_weight["etfProxy"] = True
        if main_results["Magnificent 7"].get("local"):
            equal_weight["local"] = main_results["Magnificent 7"]["local"]
        if mag7_capw.get("local"):
            main_results["Magnificent 7"]["local"] = mag7_capw["local"]
        main_results["Magnificent 7"].update({
            "ytd":         mag7_capw["ytd"],
            "w52Low":      mag7_capw["w52Low"],
            "w52High":     mag7_capw["w52High"],
            "l30d":        mag7_capw["l30d"],
            "weights":     mag7_capw["weights"],
            "weightMethod":"cap-weighted",
            "ticker":      "MAG7-CAPW",
            "etfProxy":    False,
            "equalWeight": equal_weight,
        })
        print(f"  → cap-weighted YTD {mag7_capw['ytd']:+.2f}%  (equal-weight/MAGS was {equal_weight['ytd']:+.2f}%)")
        print("  weights: " + "  ".join(f"{t}:{w:.1f}%" for t, w in mag7_capw["weights"].items()))
    else:
        print("  ⚠ Cap-weighted Mag7 calc failed — keeping MAGS equal-weight as the primary metric")

    # 4) Long-term Market Summary (monthly, max history)
    next_step = 3 + len(SUB_MARKETS) + 1
    print(f"\n[{next_step}] Long-Term Summary – monthly max history")
    # Fetch monthly FX (max period)
    fx_monthly = {}
    for ccy, fx_ticker in FX_TICKERS.items():
        series = fetch_monthly_max(fx_ticker)
        fx_monthly[ccy] = series
    fx_monthly["CHF"] = None

    # ── SPI CH Market: CHSPI.SW ETF (clean, direct) for 1Y-10Y,
    #                   splice with SIX TR index for 15Y/20Y  ──────────────
    print("  Building SPI CH Market series …", end=" ", flush=True)
    spi_chf_series = _build_spi_chf_series()
    if spi_chf_series:
        print(f"OK ({len(spi_chf_series)} months, spliced)")
    else:
        print("⚠ failed")

    lt_tickers = list({t for _, t, c, _, _ in LONGTERM_MARKETS
                       if t and t != "__SPI_SIX__"})
    print(f"  Downloading {len(lt_tickers)} tickers (monthly, max) …", end=" ", flush=True)
    lt_raw = {}
    for ticker in lt_tickers:
        s = fetch_monthly_max(ticker)
        if s:
            lt_raw[ticker] = s
    print(f"OK {len(lt_raw)}/{len(lt_tickers)}")

    lt_results = []
    for name, ticker, ccy, group, index_desc in LONGTERM_MARKETS:
        entry = {"name": name, "group": group, "index": index_desc,
                 "ticker": "CHSPI.SW + SPI TR (SIX)" if ticker == "__SPI_SIX__" else (ticker or "—")}

        if ticker == "__SPI_SIX__":
            chf_monthly = spi_chf_series
            if not chf_monthly:
                entry["returns"] = {str(y): None for y in LONGTERM_PERIODS}
                lt_results.append(entry)
                continue
        elif not ticker or ticker not in lt_raw:
            entry["returns"] = {str(y): None for y in LONGTERM_PERIODS}
            lt_results.append(entry)
            print(f"  {name:35s}  ⚠ no data")
            continue
        else:
            etf_series  = lt_raw[ticker]
            proxy = LONGTERM_PRE_INCEPTION_PROXIES.get(ticker)
            if proxy:
                proxy_series = fetch_monthly_max(proxy)
                if proxy_series:
                    etf_series = _splice_pre_inception(etf_series, proxy_series)
                    entry["ticker"] = f"{ticker} + {proxy}"
                else:
                    print(f"  ⚠ pre-inception proxy {proxy} for {ticker} unavailable")
            chf_monthly = build_chf_monthly(etf_series, fx_monthly.get(ccy))

        entry["returns"] = {
            str(y): annualized_return(chf_monthly, y)
            for y in LONGTERM_PERIODS
        }
        lt_results.append(entry)
        avail = sum(1 for v in entry["returns"].values() if v is not None)
        print(f"  {name:35s}  {avail}/{len(LONGTERM_PERIODS)} periods  "
              + "  ".join(f"{y}Y:{entry['returns'][str(y)]:+.1f}%"
                          if entry["returns"][str(y)] is not None else f"{y}Y:—"
                          for y in LONGTERM_PERIODS))

    # 5) World Market Cap (reuses already-downloaded fx_monthly and ETF data)
    next_step2 = next_step + 1
    print(f"\n[{next_step2}] World Market Capitalisation (dynamic, baseline Q2 2026)")
    world_mktcap = calc_world_mktcap(fx_monthly, cached_series=lt_raw)
    for r in world_mktcap["regions"]:
        print(f"  {r['name']:28s}  {r['pct']:2d}%  ${r['trillions']:.1f}T")
    print(f"  Total: ${world_mktcap['totalT']:.1f}T  (baseline {world_mktcap['baseline']}, scaled to {world_mktcap['updatedTo']})")

    # 5b) MAG7
    next_step3 = next_step2 + 1
    print(f"\n[{next_step3}] MAG7 Market Cap (dynamic, baseline Q1 2026)")
    mag7 = calc_mag7(world_mktcap["totalT"])
    print(f"  MAG7 total: ${mag7['totalT']:.1f}T  ({mag7['worldPct']}% of world / {mag7['usPct']}% of US)")
    for s in mag7["stocks"]:
        print(f"    {s['name']:12s}  ${s['trillions']:.2f}T")

    # 5c) Hyperscaler Capex (SEC EDGAR XBRL, quarterly TTM)
    next_step4 = next_step3 + 1
    print(f"\n[{next_step4}] Hyperscaler Capex (SEC EDGAR XBRL)")
    try:
        hyperscaler_capex = fetch_hyperscaler_capex()
        print(f"  → {len(hyperscaler_capex['companies'])}/5 companies computed")
    except Exception as e:
        print(f"  ⚠ Hyperscaler Capex fetch failed: {e}")
        hyperscaler_capex = {"companies": []}

    # 5c-bis) Hyperscalers vs Treasury / corporate bond market (FRED + Treasury Fiscal Data)
    print("  Hyperscaler funding ratios (Fed Z.1, Treasury, ICE BofA OAS)")
    try:
        hyperscaler_funding = calc_hyperscaler_funding(hyperscaler_capex)
        last = hyperscaler_funding["quarters"][-1]
        print(f"  → {len(hyperscaler_funding['quarters'])} quarters, latest {last['quarterEnd']}: "
              f"{last['pctOfCorpNetIssuance']}% of US corp net issuance, "
              f"{last['pctOfTreasuryNetBorrowing']}% of Treasury net borrowing"
              + ("  (⚠ stale cached market data)" if hyperscaler_funding["stale"] else ""))
    except Exception as e:
        print(f"  ⚠ Hyperscaler funding ratios failed: {e}")
        hyperscaler_funding = None

    # 5c-ter) "Earnings bubble" monitor (Zulauf thesis): chip-maker earnings &
    #         margins (SEC EDGAR), semiconductor cycle (FRED), SOX / S&P 500 (Yahoo)
    print("  Earnings bubble monitor (SEC EDGAR chip makers, FRED, SOX)")
    try:
        from earnings_bubble import calc_earnings_bubble
        earnings_bubble = calc_earnings_bubble()
        q = earnings_bubble["quarters"][-1]
        print(f"  → {q['quarter']}: basket NI growth {q['basketGrowth']}% y/y, margin {q['basketMargin']}%"
              + (f"  (⚠ stale: {', '.join(earnings_bubble['stale'])})" if earnings_bubble["stale"] else ""))
    except Exception as e:
        print(f"  ⚠ Earnings bubble monitor failed: {e}")
        earnings_bubble = None

    # 5d) MSCI ACWI Country Weights (live ETF holdings, see fetch_etf_holdings)
    next_step5 = next_step4 + 1
    print(f"\n[{next_step5}] MSCI ACWI Country Weights (live ETF holdings)")
    try:
        acwi_country_weights = calc_acwi_country_weights()
        print(f"  → {len(acwi_country_weights['countries'])} countries, source={acwi_country_weights['source']}")
    except Exception as e:
        print(f"  ⚠ ACWI country weights failed: {e}")
        acwi_country_weights = {"asOf": None, "source": None, "countries": [], "note": ACWI_METHODOLOGY_NOTE}

    # 5d2) US / Japan share of world market cap — history (needs the ACWI country
    #      weights above to anchor Japan's baseline market cap)
    print("\nUS / Japan share of world market cap — history ...", end=" ", flush=True)
    us_share = calc_us_share_history(japan_pct_of_intl_dev(acwi_country_weights))
    if us_share["history"]:
        jp = us_share.get("japan")
        print(f"OK {len(us_share['history'])} months, US {us_share['history'][-1]['us_pct']}%"
              + (f", Japan {jp['history'][-1]['pct']}%" if jp and jp["history"] else ", Japan ⚠ unavailable"))
    else:
        print("⚠ unavailable")

    # 5e) S&P 500 Top 10 (live ETF holdings, see fetch_etf_holdings)
    next_step6 = next_step5 + 1
    print(f"\n[{next_step6}] S&P 500 Top 10 (live ETF holdings)")
    try:
        spy_top10 = calc_spy_top10()
        print("  → " + ", ".join(f"{e['symbol']}:{e['weight_pct']:.1f}%" for e in spy_top10["top10"]))
    except Exception as e:
        print(f"  ⚠ SPY top10 failed: {e}")
        spy_top10 = {"asOf": None, "source": None, "top10": [], "history": [],
                     "historyNote": SPY_TOP10_HISTORY_METHODOLOGY_NOTE}

    # 5e2) Largest US stocks — Dimensional "Large and in Charge" 1927-2019 +
    #      own reconstruction to today (largest_stocks.py)
    print("\nLargest US stocks (top 1/5/10 weight, Big Board, excess return) ...")
    try:
        from largest_stocks import calc_largest_stocks
        largest_stocks = calc_largest_stocks(fetch_etf_holdings)
        t = largest_stocks["recon"]["today"]
        print(f"  → top10 today {t['top10']}%" if t else "  ⚠ no live holdings, Dimensional data only")
    except Exception as e:
        print(f"  ⚠ largest stocks failed: {e}")
        largest_stocks = None

    # 5e3) Periodic table of annual asset-class returns in CHF, last 10 full
    #      years + YTD (periodic_table.py)
    print("\nPeriodic table of asset-class returns (CHF, 10y + YTD) ...")
    try:
        from periodic_table import calc_periodic_table
        periodic_table = calc_periodic_table()
        print(f"  → as of {periodic_table['asOf']}" + (" (stale cache)" if periodic_table.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ periodic table failed: {e}")
        periodic_table = None

    # 5e4) Annual returns of the 22 developed equity markets, ranked
    #      (MSCI country indices, net, USD + CHF; country_returns.py)
    print("\nDeveloped-market country returns (MSCI net, USD/CHF) ...")
    try:
        from country_returns import calc_country_returns
        country_returns = calc_country_returns()
        print(f"  → as of {country_returns['asOf']}" + (" (stale cache)" if country_returns.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ country returns failed: {e}")
        country_returns = None

    # 5e5) Cost of trying to time the market (Dimensional, Russell 3000;
    #      own update with IWV in USD / CHF; market_timing.py)
    print("\nCost of trying to time the market (IWV, USD/CHF) ...")
    try:
        from market_timing import calc_market_timing
        market_timing = calc_market_timing()
        print(f"  → as of {market_timing['asOf']}" + (" (stale cache)" if market_timing.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ market timing failed: {e}")
        market_timing = None

    # 5e6) Market Signal tab: four bubble-exit signals after Citi's Willer
    #      (price proxies, Yahoo daily; market_signals.py)
    print("\nMarket signals (Generals / semis / PULSE proxy / rotation) ...")
    try:
        from market_signals import calc_market_signals
        market_signals = calc_market_signals()
        print(f"  → as of {market_signals['asOf']}" + (" (stale cache)" if market_signals.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ market signals failed: {e}")
        market_signals = None

    # 5e7) Market Signal tab: sector / factor Relative Rotation Graph
    #      (weekly, vs SPY; sector_rotation.py)
    print("\nSector & factor rotation (RRG) ...")
    try:
        from sector_rotation import calc_sector_rotation
        sector_rotation = calc_sector_rotation()
        print(f"  → as of {sector_rotation['asOf']}" + (" (stale cache)" if sector_rotation.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ sector rotation failed: {e}")
        sector_rotation = None

    # 5e8) Impactfull vs ACWI & EM IMI tab: S EUR class (factsheet track +
    #      Yahoo NAV) vs MSCI ACWI NR EUR (impactfull.py)
    print("\nImpactfull S EUR vs MSCI ACWI NR EUR ...")
    try:
        from impactfull import calc_impactfull
        impactfull = calc_impactfull()
        print(f"  → as of {impactfull['asOf']}" + (" (stale cache)" if impactfull.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ Impactfull failed: {e}")
        impactfull = None

    # 5e9) Enam India tab: Enam India Opportunities (UCITS, vs MSCI India) and
    #      Enam India Growth (Cayman, vs Nifty 500), USD (enam.py)
    print("\nEnam India funds vs MSCI India / Nifty 500 (USD) ...")
    try:
        from enam import calc_enam
        enam = calc_enam()
        print(f"  → as of {enam['asOf']}" + (" (stale cache)" if enam.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ Enam failed: {e}")
        enam = None

    # 5e10) Robocap tab: RoboCap UCITS USD Founder class vs MSCI ACWI,
    #       Nasdaq 100 and the ROBO ETF, USD (robocap.py)
    print("\nRobocap USD Founder vs MSCI ACWI / Nasdaq 100 / ROBO (USD) ...")
    try:
        from robocap import calc_robocap
        robocap = calc_robocap()
        print(f"  → as of {robocap['asOf']}" + (" (stale cache)" if robocap.get("stale") else ""))
    except Exception as e:
        print(f"  ⚠ Robocap failed: {e}")
        robocap = None

    # 5f) World Value Factor vs World Cap-Weighted (live ETF prices, IWVL vs SWDA)
    next_step7 = next_step6 + 1
    print(f"\n[{next_step7}] World Value vs World Cap-Weighted ({WORLD_VALUE_TICKER} vs {WORLD_CAPWEIGHTED_TICKER})")
    try:
        world_value = calc_world_value_vs_capweighted()
        if world_value["history"]:
            latest = world_value["history"][-1]["ratio_rebased"]
            print(f"  → {len(world_value['history'])} months, rebased ratio now {latest:.1f} (100 = {world_value['history'][0]['date']})")
        else:
            print("  ⚠ no overlapping history between the two ETFs")
    except Exception as e:
        print(f"  ⚠ World Value vs Cap-Weighted failed: {e}")
        world_value = {"asOf": None, "factorTicker": WORLD_VALUE_TICKER,
                        "capWeightedTicker": WORLD_CAPWEIGHTED_TICKER, "history": [],
                        "note": WORLD_VALUE_METHODOLOGY_NOTE}

    # 5g) World Quality Factor vs World Cap-Weighted (live ETF prices, IWQU vs SWDA)
    next_step8 = next_step7 + 1
    print(f"\n[{next_step8}] World Quality vs World Cap-Weighted ({WORLD_QUALITY_TICKER} vs {WORLD_CAPWEIGHTED_TICKER})")
    try:
        world_quality = calc_world_quality_vs_capweighted()
        if world_quality["history"]:
            latest = world_quality["history"][-1]["ratio_rebased"]
            print(f"  → {len(world_quality['history'])} months, rebased ratio now {latest:.1f} (100 = {world_quality['history'][0]['date']})")
        else:
            print("  ⚠ no overlapping history between the two ETFs")
    except Exception as e:
        print(f"  ⚠ World Quality vs Cap-Weighted failed: {e}")
        world_quality = {"asOf": None, "factorTicker": WORLD_QUALITY_TICKER,
                          "capWeightedTicker": WORLD_CAPWEIGHTED_TICKER, "history": [],
                          "note": WORLD_QUALITY_METHODOLOGY_NOTE}

    # 5h) World Small Cap vs World Cap-Weighted (live ETF prices, WSML vs SWDA)
    next_step9 = next_step8 + 1
    print(f"\n[{next_step9}] World Small Cap vs World Cap-Weighted ({WORLD_SMALLCAP_TICKER} vs {WORLD_CAPWEIGHTED_TICKER})")
    try:
        world_smallcap = calc_world_smallcap_vs_capweighted()
        if world_smallcap["history"]:
            latest = world_smallcap["history"][-1]["ratio_rebased"]
            print(f"  → {len(world_smallcap['history'])} months, rebased ratio now {latest:.1f} (100 = {world_smallcap['history'][0]['date']})")
        else:
            print("  ⚠ no overlapping history between the two ETFs")
    except Exception as e:
        print(f"  ⚠ World Small Cap vs Cap-Weighted failed: {e}")
        world_smallcap = {"asOf": None, "factorTicker": WORLD_SMALLCAP_TICKER,
                           "capWeightedTicker": WORLD_CAPWEIGHTED_TICKER, "history": [],
                           "note": WORLD_SMALLCAP_METHODOLOGY_NOTE}

    # Last published values, used when a source does not answer (published_fallback.py)
    out_path = os.path.join(os.path.dirname(__file__), "live_data.js")
    published = load_published(out_path)

    # 5i) US valuation yields: FCF yield (AHP method, FRED) vs Shiller earnings
    #     yield vs 10Y — see valuation_yields.py
    print("\nUS valuation yields (FCF yield / Shiller EY / 10Y) ...", end=" ", flush=True)
    valuation_raw, valuation_stale = None, False
    try:
        valuation_raw, valuation_stale = get_valuation_raw()
        pub_asof = (published.get("valuationYields") or {}).get("asOf") or ""
        if valuation_stale and pub_asof > valuation_raw["fetchedAt"]:
            valuation_raw = None      # the published values are newer than the local cache
            raise ValueError(f"local cache older than the published values ({pub_asof})")
        valuation_yields = calc_valuation_yields(valuation_raw, valuation_stale)
        fy = valuation_yields["fcfYield"]
        print(f"OK FCF {fy[-1]['pct']:.2f}% ({fy[-1]['date']}), EY {valuation_yields['earningsYield'][-1]['pct']:.2f}%, "
              f"10Y {valuation_yields['tenYear'][-1]['pct']:.2f}%" + (" [STALE]" if valuation_yields["stale"] else ""))
    except Exception as e:
        print(f"⚠ failed: {e}")
        valuation_yields = carry_over("valuationYields", None, published)

    # 5j) Expected return (Gordon: yield + growth) vs realized 1/5/10-year return
    print("Expected return (Gordon) vs realized ...", end=" ", flush=True)
    try:
        if valuation_raw is None:
            raise ValueError("no valuation data")
        expected_return = calc_expected_return(
            valuation_raw, valuation_stale,
            valuation_yields["fcfYield"] if valuation_yields else None)
        ed, ef = expected_return["expectedDividend"], expected_return["expectedFcf"]
        print(f"OK E[R] dividend {ed[-1]['pct']:.2f}% ({ed[-1]['date']}), FCF {ef[-1]['pct']:.2f}% ({ef[-1]['date']}), "
              f"R² 10y div {expected_return['fitDividend']['10']['r2']} / FCF {expected_return['fitFcf']['10']['r2']}")
    except Exception as e:
        print(f"⚠ failed: {e}")
        expected_return = carry_over("expectedReturn", None, published)

    # 5k) Regional expected-return snapshot (dividend yield + growth + inflation, CAPE reversion)
    print("Regional expected return (snapshot) ...", end=" ", flush=True)
    try:
        us_infl = us_10y = None
        if valuation_raw and valuation_raw.get("fred", {}).get("EXPINF10YR"):
            ei = valuation_raw["fred"]["EXPINF10YR"]
            d = max(ei)
            us_infl = (d, ei[d])
        if valuation_yields and valuation_yields.get("tenYear"):
            t = valuation_yields["tenYear"][-1]
            us_10y = (t["date"], t["pct"])
        us_fcf = None
        if expected_return and expected_return.get("expectedFcfSmooth"):
            us_fcf = {"smooth": expected_return["expectedFcfSmooth"][-1],
                      "reversion": (expected_return.get("expectedFcfReversion") or [None])[-1],
                      "ahp": expected_return.get("ahpToday")}
        # USA CAPE = live Shiller CAPE vs its 30-year mean, not Siblis
        us_cape = None
        cape = (valuation_raw or {}).get("cape") or {}
        if len(cape) >= 360:
            ks = sorted(cape)
            last30 = [cape[k] for k in ks[-360:]]
            us_cape = (ks[-1], round(cape[ks[-1]], 1), round(sum(last30) / len(last30), 1))
        else:                    # no raw data: from the last published earnings yield
            us_cape = us_cape_from_yields(valuation_yields)
        # USA Total Return CAPE (Shiller's ie_data.xls, optional): neutral to dividends vs buybacks
        us_tr_cape = None
        shiller, shiller_stale = get_shiller_tr_cape()
        trc = (shiller or {}).get("trCape") or {}
        if len(trc) >= 360:
            ks = sorted(trc)
            last30 = [trc[k] for k in ks[-360:]]
            us_tr_cape = (ks[-1], round(trc[ks[-1]], 1), round(sum(last30) / len(last30), 1))
        regional_er = calc_regional_expected_return(us_infl, us_10y, us_fcf, us_cape, us_tr_cape)
        if valuation_yields and valuation_yields.get("stale"):
            regional_er["stale"].append("valuationYields")   # page: "(some inputs cached)"
        if us_tr_cape:
            print(f"[TR CAPE {us_tr_cape[1]} vs 30y {us_tr_cape[2]}, {us_tr_cape[0]}"
                  + (" STALE" if shiller_stale else "") + "]", end=" ")
        print("OK " + ", ".join(f"{r['key']} {r['erConstantPct']:.1f}% (DY {r['divYieldPct']}%, {r['divYieldSource']})"
                                 for r in regional_er["regions"]))
    except Exception as e:
        print(f"⚠ failed: {e}")
        regional_er = None

    # 5l) US equity fund flows: mutual funds + ETFs net equity purchases (Fed Z.1), cumulative by year
    print("US equity fund flows (Z.1) ...", end=" ", flush=True)
    try:
        fund_flows = calc_fund_flows()
        fy = fund_flows["years"][-1]
        print(f"OK {fy['year']} YTD {fy['totalBn']:+.0f}bn to {fund_flows['lastQuarter']} "
              f"(ann. {fy['annualizedBn']:+.0f}bn, {fy['annualizedPct']:.2f}% of cap)" + (" [STALE]" if fund_flows["stale"] else ""))
    except Exception as e:
        print(f"⚠ failed: {e}")
        fund_flows = None

    # 5m) Foreign ownership of US equities: share, net purchases vs price effect (Fed Z.1)
    print("Foreign ownership of US equities (Z.1) ...", end=" ", flush=True)
    try:
        from foreign_ownership import calc_foreign_ownership
        foreign_ownership = calc_foreign_ownership()
        fq = foreign_ownership["quarters"][-1]
        s10 = foreign_ownership["splits"].get("2010") or {}
        print(f"OK {fq['sharePct']:.1f}% of US equities, ${fq['holdingsBn'] / 1000:.1f}T at {fq['date']}"
              f" · since 2010: buying {s10.get('netBuyBn', 0):+,}bn vs prices {s10.get('priceBn', 0):+,}bn"
              f" (flow units ×{foreign_ownership['flowScale']}, check {foreign_ownership['flowCheckRatio']})"
              + (" [STALE]" if foreign_ownership["stale"] else ""))
    except Exception as e:
        print(f"⚠ failed: {e}")
        foreign_ownership = None

    # 5n) Foreign holdings of US federal debt: share, share of new debt, official custody, TIC countries
    print("Foreign holdings of US federal debt ...", end=" ", flush=True)
    try:
        from foreign_debt import calc_foreign_debt
        foreign_debt = calc_foreign_debt()
        dq, dw = foreign_debt["quarters"][-1], foreign_debt["windows"]
        print(f"OK {dq['sharePct']:.1f}% of debt held by the public, ${dq['foreignBn'] / 1000:.1f}T at {dq['date']}"
              f" · share of new debt 1y {dw['1y']['pct']}% / 10y {dw['10y']['pct']}%"
              f" · units ×{foreign_debt['foreignUnitScale']:g}"
              f" · TIC countries: {'%d rows, %s' % (len(foreign_debt['countries']['rows']), foreign_debt['countries']['months'][0]) if foreign_debt['countries'] else 'none'}"
              + (" [STALE]" if foreign_debt["stale"] else ""))
    except Exception as e:
        print(f"⚠ failed: {e}")
        foreign_debt = None

    # 6) Output
    fetched_at = datetime.now().strftime("%d.%m.%Y %H:%M")
    out = {
        "fetchedAt":       fetched_at,
        "ytdYear":         YTD_YEAR,
        "mainMarkets":     main_results,
        "subMarkets":      sub_results,
        "longTermMarkets": lt_results,
        "worldMktCap":     world_mktcap,
        "usShareHistory":  us_share,
        "valuationYields": valuation_yields,
        "expectedReturn":  expected_return,
        "regionalExpectedReturn": regional_er,
        "fundFlows":       fund_flows,
        "foreignOwnership": foreign_ownership,
        "foreignDebt":     foreign_debt,
        "mag7":            mag7,
        "hyperscalerCapex": hyperscaler_capex,
        "hyperscalerFunding": hyperscaler_funding,
        "earningsBubble":  earnings_bubble,
        "acwiCountryWeights": acwi_country_weights,
        "spyTop10":        spy_top10,
        "largestStocks":   largest_stocks,
        "periodicTable":   periodic_table,
        "countryReturns":  country_returns,
        "marketTiming":    market_timing,
        "marketSignals":   market_signals,
        "sectorRotation":  sector_rotation,
        "impactfull":      impactfull,
        "enam":            enam,
        "robocap":         robocap,
        "worldValue":      world_value,
        "worldQuality":    world_quality,
        "worldSmallCap":   world_smallcap,
    }

    out = {k: carry_over(k, v, published) if v is None or isinstance(v, dict) else v
           for k, v in out.items()}

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"// AUTO-GENERATED by fetch_data.py  –  {fetched_at}\n")
        f.write("// Do not edit manually. Re-fetch: python3 fetch_data.py\n\n")
        f.write(f"const LIVE_DATA = {json.dumps(out, ensure_ascii=False, indent=2)};\n")

    total_sub = sum(len(g) for g in sub_results.values())
    print(f"\n{'='*60}")
    print(f"  ✓ live_data.js saved  ({ok_count + total_sub + len(lt_results)} data points)")
    print(f"  Reload browser.")
    print(f"{'='*60}\n")

    # Auto-push to GitHub Pages
    import subprocess
    script_dir = os.path.dirname(os.path.abspath(__file__))
    label = datetime.now().strftime("%Y-%m-%d %H:%M")
    result = subprocess.run(
        ["git", "add", "live_data.js"],
        cwd=script_dir, capture_output=True
    )
    result = subprocess.run(
        ["git", "commit", "-m", f"data: {label}"],
        cwd=script_dir, capture_output=True, text=True
    )
    if result.returncode == 0:
        result = subprocess.run(
            ["git", "push", "origin", "main"],
            cwd=script_dir, capture_output=True, text=True
        )
        if result.returncode == 0:
            print("  ✓ Pushed to GitHub Pages.")
        else:
            print(f"  ⚠ Push failed: {result.stderr.strip()}")
    else:
        print(f"  ⚠ Commit failed: {result.stderr.strip()}")

    # Kurze Übersicht
    print("Hauptmärkte:")
    for name, data in main_results.items():
        if "ytd" in data:
            print(f"  {name[:42]:42s}  YTD {data['ytd']:+6.1f}%"
                  f"  52W [{data['w52Low']:+.1f}% … {data['w52High']:+.1f}%]")
        else:
            print(f"  {name[:42]:42s}  ⚠ {data.get('error','?')}")

if __name__ == "__main__":
    main()
