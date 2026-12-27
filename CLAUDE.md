# market-dashboard

## Earnings bubble monitor (Zulauf thesis) — last card on Hyperscaler Capex, set up 2026-12-27

User's request after a ChatGPT summary of Felix Zulauf's Nov 2026 interviews
(Julia La Roche 24 Nov, David Lin 18 Nov — not checked by us): the risk is an
EARNINGS bubble, not a valuation bubble — ~100 % earnings growth and 60–70 %
net margins at chip makers, extrapolated by the market, before new capacity
in 2028 squeezes prices and margins. One card, `earnings_bubble.py`
(`calc_earnings_bubble()` → `LD.earningsBubble`), `renderEarningsBubble()`:
1. SEC EDGAR basket (`BASKET`): NVDA, AVGO, AMD, MU, MRVL, AMAT, LRCX, KLAC.
   TTM net income growth y/y and net margin for basket, basket ex NVDA & AVGO
   (Zulauf: tech ex the largest), Nvidia, Micron + per-company table. Fiscal
   quarters → calendar quarter of (end − 45 days); aggregate only where all 8
   reported. Own `_quarterly()`: direct 3-month facts, else cumulative minus
   cumulative ending ~1 quarter earlier (Q4 = FY − 9M); tags in priority order.
   Broadcom moved net income to `ProfitLoss` in FY2025 (fallback tag);
   Marvell has two CIKs (2021 re-domicile), merged. Intel left out (losses
   make growth meaningless, not an AI supplier). Basket starts 2017.
2. FRED cycle: PPI semis `PCU334413334413`, production `IPG3344S` (y/y),
   capacity utilisation `CAPUTLG3344S`.
3. Yahoo `^SOX` / `^GSPC` month-end ratio, 1995-01 = 100.
- Not covered (paid): earnings revisions, forward P/E, DRAM spot,
  TSMC / Samsung / SK Hynix (no quarterly XBRL).
- Cache `earnings_bubble_cache.json` (git-ignored): EDGAR re-fetched every 7
  days, FRED / Yahoo every run, cached block + `stale` list on failure.
- At 2026-12-27 (Q3 2026): basket NI +153.5 % y/y (ex NVDA & AVGO +275.6 %),
  margin 53.2 % (record, 39.5 % a year earlier); Nvidia 62.5 %, Micron 69.3 %
  (Q4, NI +966 %). Semis production +13.7 % y/y, PPI +0.8 %, utilisation
  80.0 % (Nov). SOX / S&P 500 −31 % from its June 2026 high.
- Cloud sessions need the "market-dashboard" environment (allows
  data.sec.gov, fred.stlouisfed.org, Yahoo hosts) to run the data scripts.

## Last published values as fallback — `published_fallback.py`, set up 2026-12-22

The valuation-yields and Gordon cards were blank after every GitHub Actions
run since late November: a failed fetch published `null`, and the
`*_cache.json` files are git-ignored, so the runner never has them (only runs
on the user's Mac filled the cards). Now an empty dataset is taken from the
last published `live_data.js` (present in the checkout), flagged `stale`,
with its own `asOf` kept.
- `carry_over(key, value, published)` runs on all dict / `None` datasets just
  before the write in `fetch_data.py`, and earlier for `valuationYields` /
  `expectedReturn`, because the regional table needs them (US 10Y, FCF-basis
  row; US CAPE from the published earnings yield, `us_cape_from_yields()`).
- Stubs with an empty list count as missing (`MAIN_LIST`): add a new dataset
  there if its failure value is not `None`. `regionalExpectedReturn.stale` is
  a LIST, `largestStocks` uses `recon.stale`; both handled.
- Not covered: single rows inside `mainMarkets` / `subMarkets` /
  `longTermMarkets`, and `mag7` / `worldMktCap` have no stale label.
- If the local cache is OLDER than the published values, the published ones
  win (`valuationYields` / `expectedReturn` only).
- Root cause (multpl.com refusing connections) solved the same day, next
  section.

## Shiller's file replaces multpl.com — set up 2026-12-22

multpl.com refused every connection (Mac 2026-12-22; last good fetch
2026-11-23), so CAPE, S&P 500 price and dividend now come from Shiller's own
`ie_data.xls` (`_fetch_shiller()` in `valuation_yields.py`, link looked up on
shillerdata.com, one download per run shared with the TR CAPE). Sections
below that say "multpl" now mean this file.
- **10Y = FRED `GS10`** from 1953; Shiller before that and for the months
  GS10 lacks. Reason: his file has a wrong 2019-07 value (1.63, GS10 2.06).
- Dividends lag a few months: the last one is carried forward (same result
  as multpl); yield = D / P.
- **Compared with the last multpl cache** (1,750–1,870 common months to
  2026-10): mean gap CAPE 0.02 %, price 0.001 %, dividend yield 0.08 %
  (rounding), largest CAPE gap 0.8 % (2026-10); with the same FRED data the
  Gordon fits (R², mean gaps) are identical.
- **Less fresh than multpl**: updated about once a month, last month =
  close at the update. The page shows "file of <date>" (`shillerFileDate`).
- **Needs `xlrd`**: in the workflow, and installed on the Mac (2026-12-22,
  `pip install --user`, system Python 3.9). Without it a run falls back to
  cache / published values.
- At 2026-12-22: CAPE 38.3 (30y mean 29.0), 10Y 5.07, FCF yield 3.06 % (2026
  Q3), E[R] FCF smoothed 8.1 %, dividend 7.2 %, USA with CAPE reversion 2.5 %.

## Robocap tab — `robocap.html`, set up 2026-12-22

New page (nav entry "Robocap" on all pages after Enam India), at the user's
request "like ENAM and Impactfull": RoboCap UCITS Fund, USD Institutional
Founder class **IE00BYZB6R47** (launched 4.1.2016 at 100), USD, net of fees.
User: longest possible daily history, the flyer (Nov 2026 newsletter PDF)
where it is missing. `robocap.py` (`calc_robocap()` → `LD.robocap`), cache
`robocap_cache.json` (git-ignored), `stale: true` on fallback. Page CSS and
`drawChart()` copied from impactfull.html (`padR` 98).
- **Fund line, three sources**:
  - From 2.1.2019: the class's own daily NAV, Yahoo `0P00016V8C`, used as is.
    No free daily USD NAV before that was found.
  - 14.7.2016 – 31.12.2018: flyer month-ends (`FLYER_MONTHLY`), with the
    daily SHAPE of the currency-hedged GBP Founder class (`0P00016V8A.L`)
    in between, rescaled each month to hit the flyer exactly (monthly gap
    GBP vs USD ≤ 0.22 pt). An estimate, said and shaded on the page.
  - Jan – Jun 2016: flyer month-ends only.
- **Checked**: NAV vs flyer at 30.11.2026 equal within 0.01 pt for all eight
  printed periods (since launch 308.19 %); monthly returns since 2019 within
  0.03 pt except Dec 2019 (NAV 1.91 vs flyer 1.81; the flyer's own 2019 total
  of 20.10 % supports the NAV). A new flyer needs no update: later months are
  a cross-check only (`flyerCheck`).
- **Benchmarks = our choice** (the flyer names none): MSCI ACWI NR USD (MSCI
  endpoint, 892400, default), Nasdaq 100 = `QQQ`, robotics peer = `ROBO`
  (US ETFs, total return after fees). `^XNDX` has no history on Yahoo;
  `BOTZ` starts only in Sept 2016. All are read on the fund's NAV dates.
- Page: toggle `localStorage.rcBench`, ranges `rcRange`, 8 tiles, growth /
  drawdown / relative charts, stats (since launch / 5 y / 3 y, full months,
  plus max drawdown on daily data), monthly grid.
- At 17.12.2026: NAV 425.25; YTD +21.5 % vs ACWI +5.1 / Nasdaq 100 +9.0 /
  ROBO +2.1; since launch 14.1 % p.a. vs 11.4 / 18.8 / 10.6; 5 y 7.9 % p.a.
  vs 9.2 / 12.3 / 0.9; max drawdown −43.4 % (daily).
- **`MANUAL_NAV`** (2026-12-22, user's baha.com screenshot): Yahoo's NAVs can
  lag (17 Dec while baha had 21 Dec, 434.5652; 18 Dec = that minus the daily
  change shown). Hand-entered NAVs count only after Yahoo's last date, so
  Yahoo replaces them by itself; the page names them (`manualNav`). baha
  needs a login: not fetched.
- `vol-options.html` does not have the entry: add it to `NAV_LINKS` in the
  other repo.

## Missing last daily close on Yahoo — `fill_missing_last_close()`, set up 2026-12-20

User asked why Commodities showed +30 % in CHF with +18 % in USD and USDCHF
+9.5 %. Mostly compounding (1.18 × 1.095 = 1.292), the rest a date mismatch:
Yahoo's daily close of Fri 18 Dec was NaN for 19 European ETFs (.L, .SW,
.DE, .AS), so those rows stood on 17 Dec while USDCHF and the US ETFs were
on the 18th. `fill_missing_last_close()` in `fetch_data.py` (called from
`batch_fetch` and `fetch_weekly`, before `fix_unrecorded_splits`) appends
`regularMarketPrice` from the history metadata when the last close is older
than the last expected weekday session (today from 18:00 UTC, else the
previous weekday) and the quote is dated after it; logs a `⚠` line. A real
close is never replaced; on a holiday the quote is old, so nothing changes.
One extra request per late ticker (~5 s for 19). Checked live: Commodities
30.03 → 29.90, SPI 13.35 → 14.46, Small Cap 17.79 → 19.37, Gold −7.53 →
−8.27; 57 of 76 tickers unchanged. Not fixable this way: `IWVL.SW` (Value
Factor), whose Yahoo quote itself dates from 14 Dec (bars flat at 74.05).

## YTD Dashboard S&P 500 sectors (US drill-down) — set up 2026-12-15

User's request (from an "Exhibit 8 — 2026 S&P 500 Sector Returns" bar
chart): first a separate card, then (same day, user's request) moved
into the "US Equities (S&P 500)" drill-down as a second block "S&P 500 –
Sectors" under Nasdaq 100 / Russell 2000 (`buildSectorRows()` in
`index.html`, sorted by YTD, shares the drill-down's bar scale, follows
the CHF / local toggle — local = USD). Data =
`SUB_MARKETS["S&P 500 Sectors"]` (SPDR XLK … XLB, total return), a group
with no main row of its own; `add_spy_sector_weights()` adds each
sector's SPY weight from Yahoo `funds_data.sector_weightings` (Morningstar
sectors ≈ GICS). Checked 2026-12-15 (USD YTD): Energy +30.8, Staples
+15.7, Health Care +15.3 … Communication −6.8 %; the exhibit's figures
are higher (other cut-off date / source), same ranking at both ends.

## YTD Dashboard CHF / Local currency toggle — set up 2026-12-15

User's request: buttons to see the YTD Dashboard returns in local currency
or CHF. Buttons "Currency: CHF / Local currency" next to Sort
(`localStorage.ytdCcy`, default CHF); the scale, titles, subtitle, footer,
drill-downs and the 30-day card all follow it, and in local mode every
figure carries a small currency tag.
- `fetch_data.py`: each main / sub entry gets `local: {ytd, w52Low,
  w52High, l30d, ccy[, basket]}` (`calc_local_view()`):
  - The local value is the CHF value ÷ local→CHF FX
    (`calc_chf_returns(..., div_fx=)`).
  - The local currency comes from `LOCAL_CCY` by row name, falling back to
    the ETF's quote currency.
  - Non-USD/EUR/GBP rates are crossed via USD from Yahoo `XXX=X`
    (`build_local_fx()`).
  - China = HKD (MCHI is mostly HK listings). Gold (ZGLD.SW) is shown in
    USD.
- **Baskets** (`LOCAL_BASKETS`: EM, ACWI, ex-US, Pacific, Asia / Europe RE,
  EM local bonds, commodities, factor ETFs) are shown in the fund's
  currency and tagged `*`. That is NOT an MSCI local-currency index return.
- CHF rows and AGGS (CHF hedged) have local = CHF. The FX rows
  (`NO_LOCAL_VIEW`) stay vs CHF (tag "vs CHF").
- Mag7: `calc_mag7_cap_weighted()` runs a second time without USD FX, using
  the same caps. The MAGS equal-weight entry gets its `local` too.
- Checked 2026-12-15 on live Yahoo data:
  - S&P 500: +2.4 % USD / +12.2 % CHF.
  - Japan: +10.0 % JPY / +16.5 % CHF.
  - Korea: +14.7 % KRW / +34.9 % CHF.
  - China: −22.3 % HKD.
- Until a `live_data.js` with `local` exists, local mode falls back to the
  CHF figures (tag "CHF").

## World Market Cap donut — country → largest stocks drill-down, set up 2026-12-13

User's request: in the International Developed / Emerging Markets drill-down
of the World Market Capitalisation donut (`longterm.html`), click a country
to see its largest stocks. `_acwi_top_holdings_by_country()` in
`fetch_data.py` (called from `calc_acwi_country_weights()`, ishares source
only — the stockanalysis fallback has no country field) adds `nHoldings` and
`topHoldings` (top 10: `name`, `symbol`, `sector`, `pctOfCountry`,
`pctOfAcwi`) to each entry of `LD.acwiCountryWeights.countries`. Equity rows
only; weights from the CSV's Market Value (weight column has 2 decimals).
`_parse_ishares_csv()` now also keeps `market_value`, `asset_class`,
`sector`. Share classes merged by a name heuristic (`_acwi_company_key`
drops CLASS / A / H / PREF / LTD / SA … words, then `_acwi_merge_prefix_keys`
merges e.g. "PETROLEO BRASILEIRO" into "... PETROBRAS"); display name =
largest line minus trailing class / legal-form words. Page: level 3 =
`renderCountryDrilldown()` (top 10 + "Other n stocks", $ = country $ ×
weight, % of ACWI), Back = `mktcapBack()` (stock → country → regions),
`prettyName()` title-cases iShares' upper-case names (`KEEP_UPPER`
whitelist). US Market keeps its sector level + S&P top 10. Checked live
(2026-12-13): Taiwan TSMC 57 %, Korea Samsung (classes merged) 37 % + SK
Hynix 27 %, Switzerland Roche 16 / Novartis 14 / Nestlé 13 %.

## Foreign holdings of US federal debt — last card on Expected Return, set up 2026-12-08

User's follow-up to the foreign equity ownership card. `foreign_debt.py`
(`calc_foreign_debt()` → `LD.foreignDebt`), cache `foreign_debt_cache.json`
(git-ignored), stale on fallback. Card + own `<script>` block at the end of
`expected-return.html` (after the equity card).
- **FRED**: `FDHBFIN` foreign holdings (quarterly from 1970; units differ
  between FRED pages — billions vs millions — detected against
  `FYGFDPUN`, `foreignUnitScale`), `FYGFDPUN` debt held by the public
  (incl. the Fed), `WMTSECL1` NY Fed custody for foreign official accounts
  (weekly, last Wednesday of each quarter; LOWER BOUND for official
  holdings, optional).
- **Treasury TIC "Major Foreign Holders"**: `slt_table5.txt` (replaced
  `mfh.txt`, tried second). Format NOT seen from the cloud session:
  `parse_tic_table()` reads "name + ≥3 numbers" rows after a month header
  (one line, or month names + years on two lines), sets Grand Total and
  "For. Official" apart. Parse failure → no country table, logged.
  Countries = custodian country (UK, Belgium, Lux, Cayman hold for others).
- Page: tiles (share now / 10 y ago / peak; $ holdings; share of NEW debt
  bought by foreigners over 1 / 10 / 20 y; official custody % of foreign),
  range buttons (`localStorage.fdRange`: 5 / 10 / 20 y / since 1970), share
  chart (foreign + official custody, % of debt held by the public),
  cumulative increase chart (debt vs foreign vs official), country table.
- Tested on synthetic data only (FRED / Treasury blocked from the cloud).

## Foreign ownership of US equities — last card on Expected Return, set up 2026-12-08

User heard on a podcast that foreign money massively supported the US
market / Mag 7 and asked to quantify it over time. `foreign_ownership.py`
(`calc_foreign_ownership()` → `LD.foreignOwnership`), cache
`foreign_ownership_cache.json` (git-ignored), stale on fallback. Card +
own `<script>` block at the end of `expected-return.html`.
- **Fed Z.1 via FRED, quarterly from 1952**: `BOGZ1LM263064105Q` foreign
  holdings of US corporate equities (Q1 2026 ≈ $19.4T, checked on the FRED
  page), `BOGZ1FU263064105Q` net purchases, `BOGZ1FR263064105Q`
  revaluation. Share denominator = `BOGZ1LM893064105Q` (all corporate
  equities in the accounts) − `BOGZ1LM263164100Q` (foreign equities incl.
  fund shares held by US residents) — may slightly overstate the share.
  FU units auto-checked against Δlevel ≈ flow + revaluation
  (`flowScale` 1 or 0.25, ratio logged).
- Page: tiles (share now / 10 y ago / peak, $ holdings, net purchases vs
  price effect over the chosen window, Mag 7 ESTIMATE = holdings × LD.mag7
  .usPct, i.e. index weights — no free per-stock source), range buttons
  (`localStorage.foRange`: 5 / 10 / 20 y, since 1990, all), share chart and
  cumulative buying vs price-effect chart.
- **Not done**: Treasury TIC monthly flows by country (file format / access
  not checked; FRED and Treasury blocked from the cloud session).
- **First live run (2026-12-08, user's screenshots + log)**: flow check
  ratio 1.0 (FU = quarterly amounts). Share 20.8 % at 2026 Q1 (17.9 % ten
  years earlier, ~11.5 % in 2006, peak 21.3 % at 2025 Q4); holdings $18.9T
  of $91.0T US-issued. 10 y: holdings +$13.6T = buying +$1.1T (8 %) +
  prices +$11.3T; 20 y: +$16.8T = buying +$1.9T (11 %) + prices +$13.5T;
  since 2010 (log): buying +$1.22T vs prices +$13.69T. Buying picked up from
  2025 (~+$0.7T in ~5 quarters, read off the chart). Mag 7 estimate ≈ $5.7T.
  Conclusion given to the user: foreigners "supported" the US market mainly
  by staying invested (price gains), not by massive new money.

## YTD Dashboard drill-down labels — fixed 2026-12-04

User: the US Equities (S&P 500) drill-down said "Country" / "Index Weight"
although Nasdaq 100 and Russell 2000 are other indices. Cause: entries
without `subMarketsLabel` / `subMarketsSource` fell back to the EM country
defaults. `buildSubContent()` in index.html now hides the "Index Weight"
column (and the "Weights:" note) when no sub-market has a weight
(`hasWeights`). `data.js`: US → "Other US Index" (📈, not part of the
S&P 500); SPI → "Segment" (SMI / SPI Extra); Eurozone source was "MSCI EM
Index" → "EURO STOXX 50 country weights". Global Equities (Factor / Style)
also loses its empty weight column.
- Same day, user's request: (1) **own bar scale per drill-down**
  (`subPos` in `buildSubContent()`, passed to `barsHTML(..., pos)`): the
  main scale only covered main rows, so Korea (YTD +64 %, 52W high
  +130 %) ran past the right edge over its YTD figure; widening the main
  scale instead would have squashed every main bar. A drill-down widens
  its scale only when its rows go beyond the main one. (2) **Removed the
  main row "Swiss Equities – Small Caps"** (`CSSMIM.SW`, = SPI Extra) from
  `MAIN_MARKETS` and `data.js`: it duplicated "SPI Extra" in the SPI
  drill-down (`SUB_MARKETS`, kept).

## Enam India tab — `enam.html`, set up 2026-11-30

New page (nav entry "Enam India" on all eight pages, after Impactfull), at
the user's request "like the Impactfull / MSCI ACWI tab", from two PDFs: the
Enam IOF Class B factsheet and the Enam IGF newsletter (both data to
31.10.2026). The user chose BOTH funds (toggle `localStorage.enFund`) and
USD (share-class currency, figures comparable to the factsheets).
`enam.py` (`calc_enam()` → `LD.enam.funds[]`), cache `enam_cache.json`
(git-ignored), `stale: true` on fallback. Page CSS and `drawChart()` copied
from impactfull.html (`padR` 92 for longer end labels).
- **iof** Enam India Opportunities Fund – Class B USD, IE000JOF0403, Irish
  UCITS, launched 14.7.2023 at NAV 10 (12.4408 on 31.10.2026), vs **MSCI
  India NR USD** (MSCI endpoint, code 935600, daily). **igf** Enam India
  Growth Fund (Cayman) – Class A1, KYG304271011, since 20.6.2011, vs **Nifty
  500 USD** = Yahoo `^CRSLDX` (price index) / `INR=X` (newsletter uses RBI
  FX; TR vs price unknown — check the table).
- **Fund line**: hand-entered `FUNDS` figures → points (`_factsheet_points`):
  year-ends from the calendar table (IGF; chains to 530 vs chart 529) and
  rolling-period starts back-computed from 31.10.2026 (2Y and longer read
  as annualised; IOF SI 6.8 % compounds to the chart's 124.41). NAV: Yahoo
  search by ISIN at run time (`_find_nav`): NAV from launch → whole line =
  daily NAV + monthly stats (`_stats` from impactfull.py); NAV covering
  31.10.2026 only → chained after it; none → factsheet points only (line
  stops on 31.10.2026). The user's Yahoo search on 2026-11-26 was only for
  Impactfull; whether Yahoo has these ISINs is unknown (Yahoo blocked from
  the cloud session).
- Page: fund toggle, 4 tiles (YTD, 1 y, 3 y p.a., since inception p.a.),
  range buttons (`enRange`), growth / drawdown / relative charts, calendar
  year table (with the newsletter's figures for IGF), stats (monthly NAV
  stats if NAV from launch, else the manager's printed ratios for IGF),
  "Fact sheet vs computed" table for every period (shaded if > 1 pt) — the
  first live run tells whether MSCI net / Nifty price + Yahoo FX match.
- **First live run (2026-11-30, user's screenshots)**: IOF — Yahoo HAS the
  NAV from launch (mode `nav`, last 13.8873 on 25.11.2026); NAV matches
  every factsheet period exactly. MSCI India NR USD runs a bit above the
  factsheet's "MSCI India" (YTD −13.9 vs −14.6, 1Y −13.6 vs −14.4, SI
  3.1 vs 2.8 % p.a.): the factsheet most likely uses the PRICE index, which
  flatters the fund by ~0.3–0.8 pt a year; NR kept on purpose (fair vs a
  fund net of fees), all gaps < 1 pt. IGF — no NAV on Yahoo (factsheet
  points only, line stops 31.10.2026); Nifty 500 price / Yahoo FX matches
  the newsletter within 0.1 pt (3M 0.5). Each new factsheet: update `FUNDS`
  (`asOf`, `navAsOf`, `periods`, `annual`) — needed for IGF only.

## Impactfull vs ACWI & EM IMI tab — `impactfull.html`, set up 2026-11-25 (renamed from "vs MSCI ACWI" 2026-11-26)

New page (nav entry on all seven pages, after AI Concerns / Governance):
EQUUS IMP Emerging Equity Trends (Impactfull, K. Bortoluzzi), class **S EUR
LU3281045396**, vs **MSCI ACWI NR EUR**. `impactfull.py`
(`calc_impactfull()` → `LD.impactfull`), cache `impactfull_cache.json`
(git-ignored), `stale: true` on fallback.
- **Fund series**: Jan 2020 – Oct 2026 = net monthly EUR returns
  HAND-ENTERED in `FACTSHEET_MONTHLY` from the user's PDF "Impactfull Monthly
  Teaser - October 26" (data as of 30.10.2026; the user called it the
  "September 26" factsheet). Fund launched 30.3.2026: months up to Mar 2026
  are the strategy track (model fees, ACA letter), shaded on the charts and
  grey in the table. After `FACTSHEET_LAST_DATE`: daily NAV from Yahoo
  `0P0002D4QT.F` (Morningstar feed, starts 11.5.2026, matches the factsheet's
  Jun–Oct 2026 months within 0.01 pt), chained on. Each new factsheet: append
  the month(s) and move `FACTSHEET_LAST_MONTH` / `FACTSHEET_LAST_DATE`.
- **Benchmark**: MSCI `getLevelDataForGraph`, code 892400, NETR, EUR, daily
  (one request; levels rebased to 100, never stored raw). ITD Jan 2020 – Oct
  2026 = +120.9 %, same as the factsheet.
- **Factsheet inconsistency (flagged on the page)**: the monthly table (and
  each "Year" total) compounds to +268.5 % ITD / 21.0 % p.a., but the
  headline says +342.0 % / 22.3 % p.a. The monthly table is used. Also its
  commentary says ACWI "c.-3 %" in Oct 2026; MSCI EUR NR was +0.08 %.
- Page: 4 tiles (MTD, YTD, since launch = from 31.3.2026 month-end, since
  Jan 2020 p.a.), range buttons (`localStorage.impRange`), growth of 100 /
  drawdown / relative charts, stats table (since 2020 / 3 y / since launch,
  full months only: ann. return, vol, return/vol without rf, max DD
  month-end, beta, TE, IR, hit rate, up/down capture), monthly grid Fund /
  ACWI / Δ.
- **Real NAV from launch** (2026-11-26, user's request, replaces the
  "factsheet to Oct, NAV after" cut above): the factsheet is used only for
  the track (to Mar 2026) and to bridge launch → the first month-end that
  has a Yahoo NAV (`anchor`, computed: 29.5.2026, so Apr + May 2026 are
  factsheet returns, Yahoo's NAV starting 11.5). NAV points 11.5–29.5 are
  scaled to the factsheet's May month-end; from June every point and
  monthly return is the NAV. Later factsheet months only feed
  `factsheetCheck` (NAV vs factsheet per month, shown under the stats). New
  output keys `navFrom`, `navAnchor`. No NAV → old behaviour (factsheet to
  `FACTSHEET_LAST_MONTH`). Tested on synthetic data only (Yahoo blocked
  from the cloud session).
- **Second benchmark MSCI EM IMI** (added 2026-11-26, user's request): code
  **664220** (msci.com index page), NETR EUR, same endpoint / rebasing.
  `BENCHMARKS` in `impactfull.py`; each gets `bench`, `monthly`, `stats`,
  `periods` in `LD.impactfull.benchmarks`; top-level bench / stats / periods
  stay = ACWI (output byte-identical to before on a synthetic test). EM IMI
  fetch failure only drops it. Page: "Compare with" toggle
  (`localStorage.impBench`) drives tiles, charts, stats, monthly grid; the
  other index is a thin faded line (opacity 0.35; selected one 2 px, bold
  legend) on the growth chart (all lines solid since
  2026-11-26, user's request: fund green, ACWI orange, EM IMI purple; end
  labels pushed apart when close). Not yet run on live
  data (MSCI blocked from the cloud session): first Actions run fills it, the
  toggle hides while only ACWI is present.
- **Third benchmark MSCI World Equal Weighted** (added 2026-12-11, user's
  request): code **129857** (found via `indexmaster/description/indexes?...
  &index_suite=W`), NETR EUR, key `worldew`, blue `#2a6fb0`; one more
  `BENCHMARKS` entry, the page is generic. First run (to 9.12.2026): since
  2020 fund 19.9 % vs World EW 9.0 % p.a. (ACWI 11.9, EM IMI 7.3), beta
  1.02, TE 10.0 %, IR 1.11; YTD +12.7 vs +18.9 %; since launch +9.2 vs
  +17.3 %.
- **Fourth benchmark MSCI ACWI Equal Weighted** (added 2026-12-11, user's
  request): code **129859**, key `acwiew`, gold `#c9a227`. First run: since
  2020 fund 19.9 % vs ACWI EW 6.7 % p.a., beta 1.12, TE 10.3 %, IR 1.28;
  YTD +12.7 vs +12.9 %; since launch +9.2 vs +11.8 %.
- At 2026-11-23: NAV 101.30; MTD −9.8 % vs −3.1 %; YTD +6.6 % vs +13.4 %;
  since launch +3.3 % vs +14.9 %; since 2020 track 21.0 % vs 12.3 % p.a.
  (to Oct), beta 1.12, TE 8.3 %, IR 1.05.

## Market Signal tab — `market-signal.html`, set up 2026-11-17

New page "Market Signal" (nav entry on all five pages, after Hyperscaler
Capex): four "when to exit a bubble" signals after Citi's Willer (user's
French notes; built from the description of a draft `bubble_exit_signals.py`
that was never in the repo and had only been run on a simulated market).
`market_signals.py` (`calc_market_signals()` → `LD.marketSignals`), Yahoo
daily closes (`auto_adjust=True`) from 2011 for warm-up, history shown from
2015. All parameters are constants at the top of the module. Cache
`market_signals_cache.json` (git-ignored), `stale: true` on fallback. Page =
longterm/expected-return CSS + status tiles, one card per signal, generic
`drawChart()` (inline SVG, shaded confirmed-alert episodes), shared range
buttons (`localStorage.msRange`: 1 an / 3 ans / 5 ans / Depuis 2015).
- **Confirm filter** (`confirm()`): ON after 5 consecutive sessions with the
  raw condition, OFF after 5 without (hysteresis both ways). Tiles show
  "Building (n/5)" / "fading" in between.
- **Generals**: FIXED list NVDA MSFT AAPL GOOGL AMZN META AVGO (survivorship
  / look-ahead bias on history, flagged), count below 200d MA, alert ≥ 4/7;
  vs ^GSPC below its 200d MA. Lead = sessions to the next S&P break starting
  within 63 sessions before / 189 after the alert. **Result 2015–2026: no
  real lead** — 6 alerts, leads +1 / −4 / 0 / +2 / 0 / +2 sessions (median
  +0.5), and 5 S&P breaks with no Generals alert (2015 ×2, Jan 2022, 2023
  ×2). With 7 megacaps ≈ 1/3 of the index, ≥ 4 of 7 breaking ≈ the index
  breaking.
- **Semis (proxy)**: 6-month SMH − SPY return gap; alert when < 0 after a lead
  ≥ 15 pt in the previous 126 sessions. Price proxy for Citi's capex data.
- **PULSE (proxy)**: mean of 4 rolling 3-year z-scores (S&P vs 50d MA,
  RSI14, 63d return, −VIX), re-standardized, alert > 1.5. Hit rate at
  2026-11-17: 1 of 5 alerts (20 %) followed by a ≥ 5 % drawdown within 21
  sessions vs a 15.5 % base rate; on all 90 alert days only 6.7 % — i.e. no
  edge, consistent with the simulated test (22 vs 23 %). Threshold
  uncalibrated, said on the card.
- **Rotation**: XLK / geometric mean(XLU, XLP) (geometric so MA crossings do
  not depend on price levels) vs its 100d MA. 22 episodes since 2015 — fires
  in every correction.
- At 2026-11-17: Generals 4/7 building (2/5), S&P −0.1 % vs MA, semis ALERT
  (−16.4 pt after +86 pt), PULSE −2.56 sd off, rotation ALERT (−16.7 %).
- **Dot-com backtest card** (added 2026-11-17, last card):
  `calc_dotcom_backtest()` → `LD.marketSignals.dotcom` (attached inside
  `calc_market_signals()`, own try). Same rules on 1998–2002, data from 1995.
  Cached permanently in `market_signals_dotcom_cache.json` (git-ignored, bump
  `DOTCOM_SCHEMA` or delete it to rerun). Substitutions: Generals =
  point-in-time yearly lists `DOTCOM_PIT` recalled from memory (Lucent and AOL
  are not on Yahoo, IBM stands in) + fixed March 2000 leaders; semis = ^SOX vs
  ^GSPC; rotation from mid-1999. Results:
  - S&P peak 24.3.2000 (1527), S&P break 5.10.2000 (+135 sessions), trough
    −49.1 %.
  - First alert after the peak: rotation 18.4.2000 (+17 sessions), Nasdaq
    24.5.2000, semis 29.8.2000, Generals 28.9.2000 (5 sessions before the S&P
    break). PULSE fired only on 12.3.2002.
  - No signal gave 6–9 months of warning. They work as a trend filter: the
    "fall avoided" was 83–98 % because the bear market lasted 2½ years.

## AI Concerns / Governance tab — `ai-governance.html`, set up 2026-11-25

New page (nav entry on all six pages, after Market Signal) holding two
cards MOVED verbatim at the user's request: the AI circular economy card
(from `market-signal.html`: HTML, `#ai-circ-*` CSS and its own `<script>`
with `AI_CIRCULAR`) and the governance card below (from `longterm.html`,
with `.gv-*` CSS). The page's `<style>` is a copy of market-signal.html's.
The sections below that say "card on Market Signal" / "on Long Term
Summary" for these two cards now mean this page. Nvidia row updated on the
move: Huang resigned as CEO 12.11.2026, CFO Colette Kress interim, and
was reinstated by the board on 23.11.2026 (user, 2026-11-25; also in the
`AI_CIRCULAR` Nvidia note).

## Governance concerns Mag 7 + SpaceX + Anthropic — card on AI Concerns / Governance (first placed on Long Term Summary), set up 2026-11-25

Static card `#gv-card` after "Cost of trying to time the market", in
English, from the user's PDF of the NZZ interview with Guido Palazzo (HEC
Lausanne, "The Dark Pattern", 07.11.2026). Page-only, no Python, no JS:
plain HTML + `.gv-*` CSS in `longterm.html`. Six pattern factors (ideology,
toxic leadership, corrupting goals, incentives, conformity, lawsuit breadth
/ stalled success story), then one row per company (control structure,
concerns, flag chips) and a takeaway pointing to the Market Signal tab.
Palazzo names only Musk / Tesla / SpaceX, OpenAI, Anthropic, Zuckerberg,
Bezos, Thiel; the per-company mapping and facts (public reporting to
mid-2026) are ours, said in the note. Hand-entered: update by hand.

## AI circular economy — card on Market Signal, set up 2026-11-20

Card "AI Circular Economy — Who Finances Whom" after the dot-com backtest
(before the World factor cards), from a Bloomberg graphic of AI deals (Oct
2025) and Impactfull Weekly #50 (K. Bortoluzzi, 19.11.2026). Page-only, no
Python: own `<script>` block at the end of `ai-governance.html` (moved there
2026-11-25).
- **Hand-entered** in the `AI_CIRCULAR` const there: diagram nodes / edges
  (types invest / buy / guar / warr, arrows follow the money; optional `bow`,
  `lt` = label position on the curve, `anchor`), the six closed loops and the
  Nvidia / CoreWeave watch rows (✎ on the page). Update after each Nvidia /
  CoreWeave quarter. Amounts are headline maximums, not cash paid.
- **Live**: tiles and rows from `LD.hyperscalerCapex` (capex / OCF and OCF −
  capex for MSFT, GOOGL, AMZN, META, ORCL vs 4 quarters earlier),
  `LD.hyperscalerFunding` (net debt issuance TTM, BBB OAS vs 6-month low) and
  node caps from `LD.mag7` (NVDA, MSFT, ANT).
- Diagram: inline SVG 900×560, hover / tap a node or arrow to highlight it
  and show details below; under 640 px it scrolls horizontally in its box.
- At 2026-11-20: Oracle 161 % and Amazon 128 % capex / OCF, FCF of the five
  $33bn TTM (vs $201bn a year earlier), net issuance $306bn TTM, BBB 117 bp
  (+24 bp vs 6-month low).

## Sector & factor rotation (RRG) — card on Market Signal, set up 2026-11-17

Card before the dot-com backtest on `market-signal.html`, from a pasted
French text on spotting sector / factor rotations (offer: "RRG of the 11
sectors and main factors, 8-week tails, table of quadrant changes").
`sector_rotation.py` (`calc_sector_rotation()` → `LD.sectorRotation`), cache
`sector_rotation_cache.json` (git-ignored), `stale: true` on fallback.
- **Open approximation of de Kempenaer's RRG** (JdK formulas are
  proprietary), weekly Friday closes from Yahoo daily (`auto_adjust=True`;
  the last week is partial): rs = EMA4(100 × ETF/SPY); RS-Ratio = 100 × rs /
  SMA26(rs); RS-Momentum = 100 × RS-Ratio / RS-Ratio 4 weeks earlier.
  Constants at the top of the module.
- Universe: 11 SPDR sectors (XLK … XLRE) and factors MTUM, USMV, QUAL, VLUE,
  IWD, IWF, IWM, RSP, all vs SPY. Factor ETFs overlap (style tilts, not pure
  factors), which the note says.
- **Confirmation**: a quadrant change counts after 2 consecutive weekly
  closes (`CONFIRM_WEEKS`), otherwise it is shown as "unconfirmed".
- Page: toggle 11 sectors / Factors (`localStorage.msRrgGroup`), tails of 8
  weeks, click to highlight, slider replaying the last 104 weeks (graph
  only), table = quadrant now / confirmed / weeks in it / last confirmed
  change / 4 and 8 weeks ago / relative return vs SPY 4 and 13 weeks /
  total return YTD, 1 y, 3 y p.a., 5 y p.a. each absolute and vs SPY
  (`perf`, from daily closes; relative = growth ratio, annualized the same
  way, not a difference) + a SPY benchmark row (`benchPerf`). Added
  2026-11-18; data start moved from 3 to 5 years for it.
- At 2026-11-17: XLK Lagging (−8.4 % vs SPY in 4 weeks); XLY, XLF, XLB,
  XLV, XLP, XLRE Leading; XLE → Weakening and XLU → Leading unconfirmed.
  Factors: MTUM (−11.1 % in 13 weeks), VLUE, IWF Lagging; USMV, QUAL, IWD,
  RSP Leading; IWM Improving.
- Not done from the paste: rolling betas, dispersion / correlation / PCA,
  fund flows.

## Cost of trying to time the market — last card on Long Term Summary, set up 2026-11-10

After Dimensional's Quick Take PDF "The Cost of Trying to Time the Market"
(https://my.dimensional.com/chmedia/307835/source/download/the-cost-of-trying-to-time-the-market.pdf,
MKT-62880 06/26): $1,000 in the Russell 3000 from 2001, fully invested vs
missing the best 5 / 21 / 63 / 126 consecutive trading days (held in cash at
0 %). `market_timing.py` (`calc_market_timing()` → `LD.marketTiming`),
`renderMarketTiming()`; bars + red step line like the source. Views
(`localStorage.mtView`, default Dimensional): **Dimensional 2001–2025**
(values hand-transcribed in `DIMENSIONAL`), **2001–today in USD** and **in
CHF** (iShares Russell 3000 ETF `IWV`, Yahoo, × FRED `DEXSZUS`, Yahoo
`USDCHF=X` after FRED's last day). Cache `market_timing_cache.json`.
- **Validation**: IWV on 2001–2025 gives the SAME four best-period end dates
  as Dimensional, values ~3–4 % lower (8,072 vs 8,360) = fund fees; shown in
  the note. ^SP500TR would be closer in level (8,284) but is the wrong index.
- In CHF the best month / 3 / 6 months fall in 2011–12 (franc cap), not 2020 / 2009.
- **Missing the worst** (added 2026-11-11, user's request): second toggle
  Missing the best / Missing the worst (`localStorage.mtSide`, default best);
  `missedWorst` per view = total / growth of the worst n-day run (argmin). The
  PDF has no worst runs, so the Dimensional view uses the IWV 2001–2025 runs
  applied to the index total (8,360 × IWV-missed / IWV-total). Summary text
  lists the years of best and worst runs (perfect-foresight caveat). The card
  hides the toggle while any view lacks `missedWorst`. At 2026-11-10, missing
  the worst week / month / 3 / 6 months: Dimensional 8,360 → 10,282 / 12,736 /
  14,529 / 15,580; USD 8,961 → 11,022 / 13,651 / 15,573 / 16,700 (runs end
  2020-03-12, 2020-03-23, 2008-11-20, 2009-03-05); CHF 4,533 → 5,557 / 6,875 /
  7,085 / 7,963. Worst and best runs sit weeks apart (Mar → Apr 2020, Nov 2008).
- At 2026-11-10: USD 8,951 → 7,550 / 7,124 / 6,291 / 5,822; CHF 4,553 →
  3,850 / 3,643 / 3,241 / 2,982.

## Developed-market country returns, ranked — last card on Long Term Summary, set up 2026-11-09

After Dimensional's "Annual returns for developed markets, ranked
(2006–2025)" (image from the user): 22 MSCI developed countries (no Israel,
like the source), one column per calendar year from 2006 + current-year YTD,
ranked high → low, cells = ISO3 code + return, hover/tap (or legend click)
follows a country; legend = annualized return over the full years. Toggle
In USD / In CHF (`localStorage.ctCcy`, default CHF). `country_returns.py`
(`calc_country_returns()` → `LD.countryReturns`), `renderCountryReturns()`.
- **Source = MSCI country indices NETR** via the same `getLevelDataForGraph`
  endpoint as the regional E[R] card (user OK from 2026-10-31 applies), in
  USD and in CHF directly (MSCI's own FX), no own conversion. Codes are
  "9" + ISO numeric + "00", except Germany 928000 and Singapore 998100
  (found via `indexmaster/description/indexes?...&index_scope=Country`).
  `index_codes` accepts only ONE code per request.
- **Validated**: USD annualized 2006–2025 matches Dimensional's legend for
  all 22 countries to 0.1 pt (USA 10.4 … PRT 0.3), 2006/2025 column order
  identical.
- **YTD only up to the last completed quarter-end** (user's request
  2026-11-09, to save run time): one month-end request per country and
  currency (44, ~33 s) once per quarter, every other run is served from
  `country_returns_cache.json` (git-ignored, keyed by `period` = quarter-end
  date, holds only derived returns) in ~0.1 s. In Q1 there is no YTD column.
  The YTD can therefore differ a lot from the YTD Dashboard (e.g. NLD
  +32.7 % to 30 Sep vs +15.8 % on 6 Nov 2026).

## YTD Dashboard switched from weekly to daily closes — set up 2026-11-07

Found while checking the periodic table's YTD column against the YTD
Dashboard: `batch_fetch()` / `fetch_weekly()` used Yahoo weekly bars, which
are stamped with the Monday but carry the week's LAST close. The "last point
before 1 Jan" in `calc_chf_returns()` was therefore the bar of Mon 29 Dec
2025, i.e. the close of Fri 2 Jan 2026, so every YTD skipped the first
trading day (EEM 9.83 % instead of 12.27 %, SPY 12.35 vs 11.92; Swiss rows
were unaffected because 2 Jan is a SIX holiday). The last weekly FX close was
also stale (USDCHF 0.820 vs 0.815 daily). Both now download `interval="1d"`
(names kept); 52W low/high and 30d use daily points too, so they moved a
little (e.g. EEM 52W high 28.6 → 33.5). The Mag7 cap-weighted calc reuses the
same series (positional alignment still holds within one batch).

## Periodic table of asset-class returns in CHF — card on Long Term Summary, set up 2026-11-07

Last card on `longterm.html` (after the returns table, moved there at the
user's request the same day): annual
total returns in CHF of 18 asset classes, last 10 full calendar years + the
current year to date, each column ranked high → low; hover/tap follows one
asset class. Update of Hinder Asset Management's "Jahresrenditen der
Hauptanlageklassen in Schweizer Franken 2010-2020" PDF (same classes and
colours, labels in English). `periodic_table.py` (`calc_periodic_table()` →
`LD.periodicTable`), rendered by `renderPeriodicTable()`.
- **Free proxies, not the original paid indices**: ETF total returns from
  Yahoo (`auto_adjust=True`, year-end = last close of the year), ticker per
  class in `ASSETS`; Swiss equities = SPI TR from
  `data/spi_six_tr_monthly.csv`, chained with `CHSPI.SW` after its last
  month; money market = FRED `IR3TIB01{US,EZ,CH}M156N` 3-month rates
  compounded monthly (last rate carried forward, partial month prorated —
  the EZ series stops 2026-01) + FX move.
- **FX**: year-ends from FRED H.10 (`DEXSZUS`, EURCHF = DEXSZUS × DEXUSEU);
  Yahoo's `USDCHF=X` / `EURCHF=X` year-end closes were off by up to 1 pt. The
  YTD column uses Yahoo FX at BOTH ends (H.10 lags ~1 week), like the YTD
  Dashboard: rows with the same ticker as the dashboard (SPY, EEM, EWJ, EPP,
  VNQ, IPRP.AS) then match it within 0.1 pt. Other rows differ because the
  proxy differs on purpose (original Hinder indices): Swiss RE SRECHA vs
  SRFCHA, commodities CCUSAS vs ICOM, Eurozone EZU vs FEZ, EM bonds EMB (USD)
  vs EMLC (local), US bonds GOVT vs AGG, money market rates vs BIL/EXVM/CSBGC3.
- **Validation vs the 2020 PDF (2016-2020 overlap)**: most cells within ±1 pt.
  Swiss Bonds = `CSBGC0.SW` (7-15y) is 1-2 pt off — no free all-maturity Swiss
  govt series; CSBGC7 / CHESG / a yield model were worse. The PDF itself looks
  odd for 2019 RE Europe and EM bonds. US equities use SPY (EUSA is
  equal-weighted).
- Cache `periodic_table_cache.json` (git-ignored), `stale: true` on fallback.
- A static PDF version (2016-2025, no YTD) was made for the user at
  `~/Downloads/Periodic_Table_2016-2025.pdf` (Swift/CoreGraphics, outside the repo).

## Largest US stocks (Dimensional "Large and in Charge") — 3 cards on Long Term Summary, set up 2026-11-07

Three cards on `longterm.html` (before World Value), after Dimensional's
article https://www.dimensional.com/us-en/insights/large-and-in-charge-giant-firms-atop-market-is-nothing-new
(Jun 2020, CRSP data): weight of the largest 1/5/10 stocks 1927–2019, the
"Big Board" (top 10 at the start of each decade) and "Power Down" (excess
return after joining the top 10: +0.7 / −1.1 / −1.5 % at 3/5/10 y).
`largest_stocks.py` (`calc_largest_stocks(fetch_etf_holdings)` →
`LD.largestStocks`), rendered by `renderLargestStocks()`.
- **Dimensional values are hand-transcribed** from their charts
  (`DIMENSIONAL_WEIGHTS` / `_DECADES` / `_EXCESS`); CRSP is paid. Pre-1980
  ranks 5–10 in the bump chart may be a place off.
- **Extension to today = own reconstruction**: universe = iShares `ITOT`
  holdings (S&P Total Market, ~2,500 rows, new `ETF_HOLDINGS_SOURCES`
  entry), share classes merged by name; company cap at t ∝ today's weight ×
  price(t)/price(today), total market ∝ VTI; year-end, from 2009
  (`START_YEAR`). 2005–08 was unusable: constant share counts put Citigroup
  at ~7 % in 2005 (2009 bank/AIG dilution). On the 2009–2019 overlap the
  reconstruction is ~1–2 pt BELOW Dimensional (2019 top 10: 19.2 vs 21.7)
  — survivorship + float vs full cap. Today's point = holdings weights
  directly.
- **Entrants** (reconstruction bars): in the top 10 at a year-end, never at
  an earlier year-end since 2009 and not in any Dimensional decade list up
  to that year; excess = annualized total return minus VTI over 3/5/10 full
  years. Tiny sample (n = 7 / 5 / 2), dominated by Nvidia, Amazon, Boeing —
  the note says to read it as an anecdote.
- Cache `largest_stocks_cache.json` (7 days, git-ignored); requires the
  ishares source with ≥ 1000 holdings, otherwise the cards are skipped.
- At 2026-11-07: top 10 = 35.4 %, top 5 = 27.0 %, Apple 7.2 % — just under
  the 1931 record (37.8 %). Reconstruction bars: +2.4 / +1.6 / +8.6 % (mean).

## US equity fund flows by year — card on Expected Return, set up 2026-11-02

Last card on `expected-return.html`, inspired by BofA's "Chart 10: Inflows
to US stocks annualizing record $739bn in '26" (EPFR data). `fund_flows.py`
(`calc_fund_flows()` → `LD.fundFlows`), rendered by `renderFundFlows()` /
`drawFundFlows(data, unit, range)`: cumulative flow restarting at 0 each
January, current year extended (dashed) to its annualized pace, ETF and
mutual fund components as thin dashed lines on 10/20-year views. Buttons:
$bn / % of market cap (`localStorage.ffUnit`) and 10/20/40 ans/All
(`ffRange`).
- **Source = Fed Z.1 F.224 via FRED**, not EPFR (paid) or ICI: ICI's weekly
  flow pages and `combined_flows_data_YYYY.xls` return 403 (Akamai) to any
  script, checked 2026-11-02; the browser only gets 2025-2026 files anyway.
  Do NOT try to get around that block. Series: `BOGZ1FA653064100Q` (mutual
  funds) + `BOGZ1FA563064100Q` (ETFs) net purchases of corporate equities,
  $m SAAR (quarter = /4); `BOGZ1LM893064105Q` all corporate equities level
  for the % view (start-of-year value). From 1952, cache
  `fund_flows_cache.json` (git-ignored).
- **Not the same measure as EPFR**: fund purchases, not investor flows; all
  mutual funds (incl. hybrid), US + foreign equities; ~1 quarter lag. 2021
  matches well (+$417bn vs BofA ~400) but 2025 is −$115bn vs BofA ~+550:
  mutual fund outflows of −$1.07tn (Q3 2025 alone −$2.1tn SAAR), most likely
  money moving to collective investment trusts / direct holdings, which Z.1
  does not offset here. Flagged in the note.
- At 2026 Q2: +$250bn YTD, +$501bn annualized (0.46 % of cap) — the
  fastest pace in $, but the record in % of cap is 1996 (2.70 %).

## Expected Return tab — `expected-return.html`, set up 2026-10-31

The three valuation / expected-return cards (US valuation yields, Gordon
expected vs realized, regional snapshot) were MOVED from `longterm.html` to
a new page `expected-return.html` ("Expected Return" in the nav of all four
pages). Same CSS (copied from longterm.html's <style>), same `live_data.js`
keys; the render functions moved verbatim. Sections below that say "card on
Long Term Summary" now live on this page. The regional table also has a
shaded **"USA — FCF basis"** row (`basis: "fcf"`, built from
`expectedFcfSmooth` / `expectedFcfReversion` / `ahpToday` passed by
fetch_data.py as `us_fcf`), with the AHP variant shown in red under the
reversion and CHF columns. Bar chart (2026-12-15, the user was surprised
that the FCF row's grey bar is ABOVE its constant-valuation bar): for that
row the grey bar is an FCF-yield reversion (rebuilt yield 3.38 % vs 3.23 %
mean → +0.4 pt), not a CAPE one. The chart now says so under the row label
and in the legend, and draws the AHP variant as a red diamond with its
value in each currency view (e.g. 3.6 % in CHF unhedged vs grey 6.9 %).

## Regional expected-return snapshot — card on Long Term Summary, set up 2026-10-31

`regional_expected_return.py` → `LD.regionalExpectedReturn`, rendered by
`renderRegionalER()` (table + bars) after the Gordon card. USA, World ex USA,
EM (USD) and Switzerland (CHF): E[R] = dividend yield + 1.5 % real growth
(`REAL_GROWTH_PCT`, same for all) + expected inflation (Cleveland Fed 10y for
USD, `CHF_INFLATION_PCT` = 1 % for CHF); reversion column = × (CAPE_ref /
CAPE)^(1/10); local 10Y (US: multpl 10Y from the valuation card; CH: FRED
IRLTLT01CHM156N) for the premium.
- **Dividend yield**: MSCI index-data endpoint (`getLevelDataForGraph`,
  GRTR vs STRD over 12 months; codes USA 984000, World ex USA 991000, EM
  891800, Switzerland 975600). The user explicitly OK'd automated use on
  2026-10-31 for this PERSONAL dashboard (reverses the earlier "not scraped"
  note): one request per series per run, raw levels never committed
  (`regional_expected_return_cache.json` is git-ignored and holds only the
  derived yields), only derived figures published. MSCI now refuses dates
  before 1997-01-01 (gross variants start 2000-12). Fallback: trailing-12m
  ETF distributions via yfinance (IVV / EFA / EEM / EWL). Tested from the
  browser only; first Python run will tell (`divYieldSource` shows which).
- **CHF view** (added 2026-10-31): for USD regions, unhedged = relative PPP
  (× (1 + 1 % CHF inflation) / (1 + US expected inflation)), hedged = × (1 +
  CH 10Y) / (1 + US 10Y) as the long-run cost of a rolling hedge (10Y gap
  used instead of the 3m gap — US TB3MS 3.94 % vs CH 3m −0.04 % in Sept
  2026 — because the horizon is 10 years). Table columns + bar-chart toggle
  (Local currency / In CHF unhedged / hedged, `localStorage.regionalErView`);
  in CHF views the red tick is the CH 10Y for every region.
- **CAPE**: hand-entered in `CAPE_SNAPSHOT` each quarter (Siblis /
  Research Affiliates); Switzerland has no reference level → no reversion.
  **USA since 2026-12-15 (user's request)**: live Shiller CAPE from the
  valuation card's multpl table (last month, may be partial) vs its own
  30-year mean, passed as `us_cape` by fetch_data.py; Siblis USA (35.9 /
  20y avg 24.1) is only the fallback. Reason: an article quoted CAPE ~38,
  30y avg ~29, dot-com peak 44 — our Shiller data gives 36.4 (Nov 2026),
  29.0 and 44.2 (Dec 1999), while Siblis' level is lower (35.9 vs Shiller
  40.4 in Sept 2026). Reversion adj USA: −2.3 %/yr (was −4.0 with Siblis).
  **Total Return CAPE** (same day, user's request — buybacks bias the classic
  CAPE up): `get_shiller_tr_cape()` in valuation_yields.py reads Shiller's
  `ie_data.xls` (link looked up on shillerdata.com, its URL changes each
  update; needs **xlrd**, added to the workflow's pip install), cache
  `shiller_cape_cache.json` (git-ignored); never raises, no xlrd / no fetch
  → cache or no TR rows. USA row gets `trCape`, `trCapeRef` (30y mean),
  `trValuationAdjPct`, `trErReversionPct` (+ CHF), shown in purple under
  the CAPE figures; the main reversion stays on the classic CAPE. Dec 2026:
  TR CAPE 40.8 vs 30y mean 31.6 (peak 48.1 Dec 1999) → −2.5 %/yr, vs
  classic 38.3 / 29.0 / 44.2.
- **Why no historical lines**: Gordon per country on the JST Macrohistory
  Database (R6, 1870-2020) failed outside the US (trailing dividend growth
  unstable, R² 0.0-0.3; Swiss series has 1926-59 gaps and implausible
  years; some JST country returns are year-average based, e.g. USA 2018
  +14 %). `JST_REFERENCE` keeps only derived 1960-2020 real returns, with
  the CC BY-NC-SA 4.0 attribution — personal / non-commercial use only.

## Expected return (Gordon) vs realized — card on Long Term Summary, set up 2026-10-31

Card "US Equities — Expected Return (Gordon) vs Realized Return", right after
the valuation-yields card. `calc_expected_return()` in `valuation_yields.py`
(→ `LD.expectedReturn`), rendered by `renderExpectedReturn()` /
`drawExpectedReturn(data, h, range)`. FRED + multpl are fetched ONCE per run
by `get_valuation_raw()` and shared with `calc_valuation_yields()`.
- E[R] = yield × (1 + g) + g, strictly ex ante (trailing 10-year g):
  - dividend version, monthly from 1881: S&P 500 dividend yield (multpl
    dividend-YIELD table) + trailing 10y growth of nominal D = yield × price.
    multpl's "S&P 500 Dividend" table is inflation-adjusted — don't use it.
  - FCF version, quarterly from ~1957: corporate FCF yield (card above) +
    trailing 10y growth of nominal corporate GVA (A451; aggregate FCF growth
    is too erratic to use directly).
  - FCF version with SMOOTHED g (dashed, the headline figure, added
    2026-10-31): g = trailing 20y real growth of corporate GVA (GDPDEF-deflated)
    + expected inflation (Cleveland Fed EXPINF10YR from 1982, trailing 10y
    GDPDEF inflation before) → `expectedFcfSmooth`, from 1967. Reason: the
    trailing 10y nominal g was 6.4 % in 2026 (2021-23 inflation) and 2.9 % in
    2016 (post-2008 trough); the smoothed g gives ~4.7 % and ~3.9 %.
  - FCF-yield reversion (purple, `expectedFcfReversion` / `fitFcfReversion`,
    added 2026-10-31 after the user pointed out that CAPE scenarios contradict
    the FCF thesis of the yields card): smoothed-g E[R] × (4q-avg FCF yield /
    expanding mean since 1952)^(1/10), from 1967, strictly ex ante. Best fit
    of all versions: R² vs realized 10y 0.59, mean gap −1.0 pt; it overshoots
    at extremes (2000, 2009). `ahpToday`: same calc for today with the
    published AHP yield 2.59 % → their 3.18 % mean (5.3 % vs 8.7 % with the
    rebuild) — the gap between the two is the open question flagged on the
    yields card. CAPE scenarios kept on the right-hand scale for contrast only.
  - CAPE-reversion scenarios (added 2026-10-31, `scenarios` / `fitScenarios`,
    `SCENARIO_CAPES = (30, 25)`): smoothed-g E[R] × (target/CAPE_t)^(1/10).
    Drawn ONLY as today's fan on a right-hand scale (with the 10Y from
    `LD.valuationYields`), not as history: with fixed targets the historical
    lines explode (+35 %/yr in 1982 at CAPE 7) and are biased (mean gap
    −3.6 / −5.7 pt), although their R² vs realized 10y is higher (0.51 vs
    0.45) — reversion carries information, a fixed target does not.
- Realized: S&P 500 nominal total return (Shiller method, (P + D/12)/P_prev,
  multpl price table) over the NEXT 1 / 5 / 10 years, annualized, plotted at
  the start date; the current (partial) month is never used as an end point.
- Buttons: horizon (Réalisé 1 an / 5 ans / 10 ans, default 10) and period
  (10/20/30/50 ans, depuis FCF, All); choice kept in localStorage
  (`erHorizon`, `erRange`). Headline shows R² of each version vs the selected
  horizon (`fitFcf` / `fitDividend`), and the legend the mean realized −
  expected gap (≈ multiple expansion).
- Offline test on Shiller-mirror data (fake GVA): R² dividend version ≈ 3 % /
  10 % / 9 % at 1 / 5 / 10 y — trailing dividend growth is noisy and buybacks
  bias it down after the 1980s; the FCF version fits better. Overlapping
  windows: ~14 independent 10-year periods since 1881, R² is indicative only.

## US valuation yields — FCF yield vs Shiller earnings yield vs 10Y, set up 2026-10-31

New card on `longterm.html` (after the US/Japan share chart), rendered by
`renderValuationYields()` from `LD.valuationYields`, built by
`calc_valuation_yields()` in the new module `valuation_yields.py`.
Three yields on one % scale, each as long as free data allows:
- **FCF yield of the whole US corporate sector** (listed + unlisted), quarterly
  from 1952, rebuilt with the method of Atkeson, Heathcote & Perri, "A
  Macroeconomic Perspective on Stock Market Valuation Ratios" (Minneapolis Fed
  Staff Report 682 / NBER WP 34748, 2026): FCF = NIPA 1.14 GVA − compensation −
  production taxes less subsidies − business transfers − corporate income tax −
  Z.1 gross investment (nonfin. incl. inventories + financial), over Z.1 market
  value of nonfinancial assets (nonfin. corp + domestic financial). 9 FRED
  series, one request each (series IDs in the module docstring). Dated at the
  quarter-end month.
- **Shiller earnings yield** = 1 / CAPE, monthly from 1881, and the **10Y**
  (Shiller long rate pre-1953, then GS10), both scraped from multpl.com tables
  (Shiller's ie_data.xls changes URL each update and needs xlrd).
- Cache: `valuation_yields_cache.json` (git-ignored), `stale: true` on fallback.
- **Range buttons** (added 2026-10-31): 1 an / 3 ans / 5 ans / 10 ans / Depuis 1952
  / All (`VALUATION_RANGES`, default All, last choice kept per viewer in
  `localStorage.valuationRange`). `renderValuationYields()` sets headline figures
  and buttons; `drawValuationYields(data, range)` redraws the SVG. Windows of
  ≤ 10 years zoom the y-axis on the data (no forced 0 %), use quarterly x-ticks
  under ~3.5 years, show FCF quarters as dots, and label the AHP published dot.

**Validation (2026-10-31)**: rebuilt FCF yield = 3.11 % avg 1980Q2–81Q1 (paper
3.10 %), 3.20 % avg 2021Q4–22Q3 (paper 3.07 %), mean since 1952 3.23 % (paper
3.18 %). **But the recent level is higher**: 3.5 % at 2026Q1 vs the paper's
published 2.59 %, and the paper's "sharp decline since 2023" is not visible
in the rebuild. Most likely cause: the paper's FDI / residence-basis
adjustment to enterprise value and the exact Z.1 investment lines
(FA105019085 / FA105020005 / FA795013005, not on FRED). The published 2.59 %
is therefore drawn as a red dot (`AHP_PUBLISHED`) and the chart note says the
last two years are indicative. Update `AHP_PUBLISHED` if the authors publish
a newer figure. An earlier chat summary quoted 3.6 % / 9.5 % / 4.6 % / 2.4 % / 3.64 %
for this paper (probably the January 2026 staff-report vintage); the NBER
revision used here gives 3.10 / 9.37 / 4.26 / 2.59 / 3.18 — use the latter.

## Unrecorded share splits on Yahoo — `fix_unrecorded_splits()`, set up 2026-10-30

`Money Market GBP` (`CSH2.L`) showed YTD -99.6% because Yahoo applied a 250:1
share split to the price on 2026-10-27 (125,770 → 503.4) but recorded no split
event and did not adjust the history, so `auto_adjust=True` could not repair
it. `fix_unrecorded_splits()` in `fetch_data.py` (called from `batch_fetch`,
`fetch_weekly` and `fetch_monthly_max`) treats a ≥10x step between consecutive
points whose ratio is within 5% of an integer as a split / reverse split and
rescales the earlier points, logging a `⚠` line. YTD is now +6.9% for
CSH2.L. A real ≥10x one-period move with an almost integer ratio would be
misread, which is very unlikely for the ETFs used here. Not applied to
`fetch_month_end_closes` (indices only).

## US share of world market cap — history chart on Long Term Summary, set up 2026-10-30

New card "US Share of World Market Capitalisation" on `longterm.html`, under
the World Market Capitalisation donut. `calc_us_share_history()` in
`fetch_data.py` (written to `LD.usShareHistory`) uses the SAME three-region
definition and proxies as the donut (`WORLD_MKTCAP_BASELINE`: US = Russell
3000 via `SPY`, International Developed via `EFA`, EM via `EEM`), so the last
point equals the donut's US %. Each region's Q2-2026 baseline cap is scaled
backward by its ETF price return; monthly, 2003-04 (EEM inception) to the last
completed month. 63.6% at 2026-09, low ~30% in 2007–2011.

**Longer history (added 2026-10-30)**: a second, dashed line `historyDeveloped`
goes back to 1972 = US vs developed markets only (no EM): `^GSPC` (S&P 500)
vs `^990100-USD-STRD` (MSCI World price index, USD; Yahoo's daily series
starts 1972-01-03), anchored on baseline US + Intl Developed (= $100.8T), Intl
Developed = World − US. Month-end closes come from daily data
(`fetch_month_end_closes()`) because Yahoo's *monthly* `^GSPC` only starts in
1985. EM cannot be included before 2003 with free data, hence two lines
instead of one; 1970 was not reachable (the MSCI World history on Yahoo
starts 1972). **Known bias**: pre-1990 values very likely understate the US
share (e.g. 42% in 1972 and 48% in 1999, vs roughly 60% and 55% recalled from
the literature, unverified) because net issuance outside the US and buybacks
inside it are ignored. An MSCI country-weight history (a CSV checked in under
`data/`, like `spi_six_tr_monthly.csv`) would be the fix. MSCI's undocumented
download endpoint was deliberately NOT scraped.

**Japan line (added 2026-10-30)**: red line (`usShareHistory.japan`, solid =
share of the 3-region world total from 2003, dashed = share of developed only
from 1972). Japan's cap = Nikkei 225 (`^N225`, daily from 1965) converted to USD
with FRED `DEXJPUS` (`fetch_usdjpy_month_end()`; plain `requests` UA, see FRED
quirks below), anchored on Intl Developed baseline × Japan's share among
DM-ex-US countries in today's iShares ACWI country weights
(`japan_pct_of_intl_dev()`; skipped if `acwiCountryWeights.source` is not
`"ishares"`, i.e. the degraded stockanalysis fallback). **Caveats**: the Nikkei
is price-weighted over 225 stocks, not cap-weighted like TOPIX (Yahoo has no
TOPIX), so it tracks Japan's true cap only roughly; the constant-share-count bias
also applies, so the 1989 peak (~32%) is likely understated.

Chosen over MSCI World / ACWI because those only give today's country weights
(`calc_acwi_country_weights`), not a history, and this keeps the chart
consistent with the donut.

- **Unadjusted closes** (`fetch_monthly_max(ticker, auto_adjust=False)`):
  total-return series would count dividends as market-cap growth.
- **Approximation**, flagged under the chart (`US_SHARE_HISTORY_METHODOLOGY_NOTE`):
  constant share counts assumed (no buybacks/issuance/IPOs), EFA excludes
  Canada and is large/mid cap only. Old values can differ from official MSCI
  ACWI / Dimensional figures — never present as an official series.

## Long Term Summary 20Y column — pre-inception splices, set up 2026-10-07

The 20Y column was blank for most stocks because their UCITS ETFs are
younger than 20 years. `LONGTERM_PRE_INCEPTION_PROXIES` in `fetch_data.py`
now extends two of them backwards with a longer series in the same currency,
via `_splice_pre_inception()` (the same splice the SPI already used, now
shared):
- US Stock Market: `CSPX.L` (2010) preceded by `^SP500TR` (S&P 500 TR
  index, 1988). 20Y = +8.80%.
- Emerging Markets: `IEEM.SW` (2009) preceded by `EEM` (US-listed, 2003).
  20Y = +3.68%.

Only months before the ETF's inception come from the proxy, so 1Y–15Y are
unchanged. The proxy part ignores the UCITS fund's fees and withholding-tax
drag. Global Real Estate (`IWDP.L`) and Swiss Real Estate (`SRECHA.SW`) stay
blank at 20Y: nothing on Yahoo goes back far enough (`IFGL`, the oldest
candidate, starts 2007-11 and is ex-US only).

Related fix the same day: the SPI's pre-2014 SIX TR history used to be read
from `~/portfolio-backtest`, which the GitHub Actions runner can't see, so
the deployed site showed blank 15Y/20Y for the SPI. It is now checked in as
`data/spi_six_tr_monthly.csv`.

## Hyperscaler funding ratios (4 new charts on the Hyperscaler Capex tab), set up 2026-10-05

`hyperscaler-capex.html` has 4 new cards under "Competing for the same
dollar", each tracking how the 5 big hyperscaler bond issuers (Microsoft,
Alphabet, Amazon, Meta, Oracle) compete with the US Treasury for funding:

1. **Hyperscaler net issuance / US corporate bond net issuance (TTM %)**
2. **Hyperscaler net issuance / Treasury net new borrowing (TTM %)**
3. **Spread vs Treasuries by rating (OAS, bp)**
4. **Capex / operating cash flow (TTM %)**, with a dashed 100% reference
   line (above it, capex exceeds internally generated cash)

Ratios 1–3 are computed in the new `hyperscaler_funding.py`
(`calc_hyperscaler_funding()`, called from `fetch_data.py` right after the
Hyperscaler Capex block, written to `LD.hyperscalerFunding`). Ratio 4 is a
new `capexToOcfTTM` field per quarter in `hyperscaler_capex.py`.

**Methodology substitution, net vs net, not gross**: the original request
used "US IG issuance" (gross, the SIFMA series behind Vanguard's ~11%
figure). SIFMA's data download is gated behind a contact form, so it is not
used. Both sides are measured net instead:
- Hyperscaler net issuance is debt proceeds minus repayments, TTM, from SEC
  EDGAR cash-flow statements. It includes EUR/CHF/GBP issues.
- The market denominator is Fed Z.1 `BOGZ1FA103163005Q`. That is net bond
  issuance by all US nonfinancial corporations, all ratings. It is
  SAAR in $ millions, so each quarter = value × 1e6 / 4, summed over 4
  quarters.
- The Treasury denominator is the change in debt held by the public over
  the same 12 months (Treasury Fiscal Data `debt_to_penny`).

So the corporate-share figure (~66% at Q2 2026) is NOT comparable to
Vanguard's ~11% gross-share figure. Net supply is much smaller than gross,
because most gross issuance refinances maturing bonds. A ratio is shown as
blank whenever its denominator is below $100bn (`MIN_DENOMINATOR_USD`, e.g.
2022, when corporates were net repaying). A blank shows as a break in the
line, not as a spike.

**Spreads are rating-bucket proxies, not issuer-level spreads**: they use
ICE BofA US Corporate OAS indices on FRED:
- `BAMLC0A1CAAA` (AAA) for Microsoft
- `BAMLC0A2CAA` (AA) for Alphabet, Amazon and Meta
- `BAMLC0A4CBBB` (BBB) for Oracle

FRED only serves the last ~3 years of ICE data, so the chart starts around
2023-10. Persisting it ourselves to build a longer history is a possible
follow-up.

**FRED fetch quirks**, as found while building this:
- A browser-like `User-Agent` gets tarpitted (connection timeouts), so
  keep the default `requests` UA.
- Mixing quarterly and daily series in one `fredgraph.csv` request
  returns a zip, not a CSV, so use one request per frequency.
- FRED intermittently blocks bursts. Hence retries plus
  `hyperscaler_funding_cache.json` (git-ignored). On fetch failure the
  last cached market data is used, flagged `stale: true`, and the chart
  notes say so.

**Two pre-existing bugs in `hyperscaler_capex.py` fixed along the way**:
- **Debt issuance was silently zero/partial for MSFT, GOOGL and ORCL.**
  Each company reports proceeds under a different XBRL tag, so
  `FALLBACK_TAGS["debt_issuance"]` now lists the tags actually used:
  - `ProceedsFromDebtMaturingInMoreThanThreeMonths` (Microsoft)
  - `ProceedsFromDebtNetOfIssuanceCosts` (Alphabet)
  - `ProceedsFromIssuanceOfSeniorLongTermDebt` / `ProceedsFromIssuanceOfDebt` (Oracle)

  A matching `debt_repayment` metric was added. Both use max-per-period
  merging across tags (`MAX_MERGE_METRICS`). Caveat: Alphabet's tag may
  include some short-term debt historically, which inflates its gross
  figures more than its net ones.
- **TTM sums could straddle non-consecutive quarters.** When a company
  had gaps in a tag's history, `_rolling_ttm` summed 4 values from
  different years. Both TTM helpers now require the 4 quarter-ends to span
  250–300 days (`_is_four_consecutive_quarters`). Side effect: Microsoft's
  capex-based charts now start at Q1 2025, because its quarterly D&A
  before that sits under a custom `msft:` tag, not a us-gaap tag.
  Supporting that tag would restore Microsoft's earlier history.

`CACHE_SCHEMA_VERSION` (3) in `hyperscaler_capex.py` invalidates any
`hyperscaler_capex_cache.json` written before these changes, so the 7-day
cache does not serve stale-schema data.

Values at Q2 2026: hyperscaler net issuance $238bn TTM, which is 65.8% of
US nonfinancial corporate net bond issuance ($361bn) and 8.7% of Treasury
net borrowing ($2.73tn). Spreads were AAA 41bp, AA 60bp and BBB 104bp.
Verified via scratch patch + browser, with no console errors.

## Full ticker-mislabeling audit — 3 more bugs found and fixed, set up 2026-09-17

Follow-up to the Swiss Bond Index fix below: since that fix and the CHF
bond fix before it were both found by spot-checking individual rows, the
user asked to systematically check *every* ticker used across the
dashboard for the same kind of mislabeling. Method: de-duped all ~73
unique tickers across `MAIN_MARKETS`, `SUB_MARKETS`, `LONGTERM_MARKETS`,
and the World Value/Quality/Small-Cap factor tickers, pulled each one's
`longName`/`currency`/`category`/`longBusinessSummary` via `yfinance`, and
compared against the dashboard row label each ticker is used under. 70 of
73 were confirmed consistent; 3 genuine bugs were found, ranked by
severity:

1. **`"EUR Bonds"` / `IBGE.L` — dead ticker (most severe: silently blank).**
   `IBGE.L` returns zero price data from Yahoo Finance
   ("possibly delisted; no price data found") on both the weekly and
   monthly fetch paths — this row was silently showing a `"Keine Daten
   (IBGE.L)"` error instead of real data. Replaced with `SEGA.L` (iShares
   Core € Govt Bond UCITS ETF, LSE-listed, GBP-quoted), a live, broad
   all-maturity Eurozone government bond fund — same govt-bond role the
   row was meant to have.
2. **`"Global Bonds (CHF hedged)"` / `AGGH.SW` — wrong currency hedge
   (silent FX bug).** Confirmed via yfinance: `AGGH.SW`'s `longName` is
   "...EUR Hedged (Acc)", `currency` is `EUR` — not CHF. Because the row's
   `tickerCcy` was set to `"CHF"`, `build_chf_monthly()`/`calc_chf_returns()`
   skipped FX conversion entirely (treating the series as "already CHF"),
   silently missing the EUR/CHF layer every day. Replaced with `AGGS.SW`
   (iShares Core Global Aggregate Bond UCITS ETF **CHF** Hedged), confirmed
   via yfinance to have `currency: CHF` — the genuine CHF-hedged share
   class of the same fund family.
3. **`"Asian Real Estate (Equities)"` / `RWX` — wrong geography (label
   wrong, data live but misleading).** `RWX` (SPDR DJ International Real
   Estate) tracks ex-US real estate broadly (Europe/Asia/Australia/Canada
   mixed) per its own index methodology, not an Asia-specific index —
   confirmed via its `longBusinessSummary`. Replaced with `IASP.L`
   (iShares Asia Property Yield UCITS ETF), the genuine Asia-only fund.

| Row | Before | After | 1yr | 52W Low | 52W High | 30d |
|---|---|---|---|---|---|---|
| Asian Real Estate (Equities) | RWX | IASP.L | -3.33% | -7.78% | +4.85% | -0.98% |
| Global Bonds (CHF hedged) | AGGH.SW | AGGS.SW | -3.42% | -3.42% | +0.90% | -1.19% |
| EUR Bonds | IBGE.L (dead) | SEGA.L | -1.12% | -3.62% | +15.02%* | -0.98% |

\* `SEGA.L`'s +15.02% 52W high is a known, dashboard-wide methodology
artifact of `calc_chf_returns()` (it's the cumulative return since the
last pre-Jan-1 data point, computed across the whole trailing series, not
a literal rolling 52-week price high) — not a bug introduced by this
ticker swap, same behavior every other row's 52W figures already have.

`"Global Bonds (CHF hedged)"` is also used in `LONGTERM_MARKETS` (Long
Term Summary tab), updated the same way:

| Period | Before (AGGH.SW) | After (AGGS.SW) |
|---|---|---|
| 1yr  | +0.30% | -2.45% |
| 5yr  | +0.82% | -3.52% |
| 10yr | +0.75% | — |
| 15yr | — | — |
| 20yr | — | — |

(`AGGS.SW` has slightly less history than `AGGH.SW` — 103 months vs 102,
both since 2018 — so the 10yr column, previously blank-but-wrong under
`AGGH.SW`'s incomplete-hedge data, is now correctly blank for
insufficient history instead.)

Changed in `fetch_data.py`'s `MAIN_MARKETS` (all three rows) and
`LONGTERM_MARKETS` (Global Bonds CHF hedged only — no `LONGTERM_MARKETS`
entry exists for the other two), and in `data.js`'s matching `MARKETS`
entries (ticker label only, for display). Verified via scratch patch +
browser on both `index.html` and `longterm.html`: all new figures match,
"EUR Bonds" no longer shows a "no data" error, no console errors.

## Fixed mislabeled Swiss Bond Index ticker on Long Term Summary, set up 2026-09-17

Follow-up to the CHF bond ticker fix below: `LONGTERM_MARKETS`'s `"Swiss
Bond Index"` row (Long Term Summary tab) had the same mislabel as the YTD
Dashboard's `"CHF Bonds"` did — it used `CHCORP.SW`, the iShares Core CHF
**Corporate** Bond ETF, under a name implying a broad/government bond
index. Switched to `CSBGC7.SW` (iShares Swiss Domestic Government Bond
3–7yr ETF), the same government-bond fund now used for `"CHF Bonds"` on the
YTD Dashboard.

Bonus: `CSBGC7.SW` also has deeper history than `CHCORP.SW` (since 2008 vs
since 2014), which fills in the Long Term Summary's previously-blank 15yr
column for this row:

| Period | Before (CHCORP.SW) | After (CSBGC7.SW) |
|---|---|---|
| 1yr  | -0.09% | -1.03% |
| 5yr  | -1.61% | +0.93% |
| 10yr | —      | +0.36% |
| 15yr | —      | +0.52% |
| 20yr | —      | —      |

Verified via scratch patch + browser: row now reads -1.03% / +0.93% /
+0.36% / +0.52% / — with the ticker and footnote updated accordingly, no
console errors. Same underlying `CSBGC{0,3,7}.SW` fund family as the YTD
Dashboard fix, applied here to `LONGTERM_MARKETS` in `fetch_data.py` only
(no `data.js` entry exists for this row — the Long Term Summary reads
`LD.longTermMarkets` dynamically from `live_data.js`).

## Fixed duplicate/mislabeled CHF bond tickers on YTD Dashboard, set up 2026-09-17

User noticed that sorting the YTD Dashboard by "52W Range" showed several
markets with suspiciously identical figures. Root cause, found by scanning
`MAIN_MARKETS` for duplicate tickers: **`"CHF Bonds"` and `"CHF Corporate
Bonds"` both used `CHCORP.SW`** — the same iShares Core CHF Corporate Bond
ETF — so the two rows were guaranteed to show identical YTD/52W figures
every single day, not a coincidence.

While hunting for a distinct, genuinely-different ticker for "CHF Bonds",
also found a second, related mislabel: **`"Money Market CHF"` used
`CSBGC0.SW`**, which per yfinance is actually the **iShares Swiss Domestic
Government Bond 7–15yr ETF** — a long-duration bond fund, not a cash-like
instrument. That explained its oddly wide 52W swing (-2.39% / +1.68%,
comparable to genuine multi-year bond funds) for a row meant to represent
"money market."

Both fixed using the same iShares Swiss Domestic Government Bond family
(`CSBGC{0,3,7}.SW`, by maturity bucket) already partly in use:

- **`"CHF Bonds"`**: `CHCORP.SW` → `CSBGC7.SW` (3–7yr Swiss government
  bonds) — now a genuine government-bond counterpart to "CHF Corporate
  Bonds", mirroring the same govt-vs-corporate split already used for EUR
  (`"EUR Bonds"` = `IBGE.L` govt vs `"EUR Corporate Bonds"` = `IEAC.AS` corp).
- **`"Money Market CHF"`**: `CSBGC0.SW` (7–15yr) → `CSBGC3.SW` (0–3yr) — the
  shortest-duration fund in the same iShares family, the closest available
  proxy to a cash-like instrument (still not true overnight/T-bill money
  market, since no such CHF-listed ETF was found, but far closer than 7–15yr
  duration).

Changed in both `fetch_data.py`'s `MAIN_MARKETS` and the matching `data.js`
entries (ticker label only, for display). Verified via scratch patch +
browser: "CHF Bonds" now shows -1.2% vs "CHF Corporate Bonds" -0.5%
(previously identical), and "Money Market CHF"'s 52W range tightened from
[-2.39%, +1.68%] to [-0.66%, +0.28%], consistent with an actual short-duration
fund. `LONGTERM_MARKETS`'s `"Swiss Bond Index"` (Long Term Summary tab) also
used `CHCORP.SW` under the same mislabel — out of scope for this fix, fixed
as a same-day follow-up, see the section above.

## Hyperscaler Capex now cached (7-day TTL) instead of re-fetched every run, set up 2026-09-17

`fetch_hyperscaler_capex()` in `hyperscaler_capex.py` was taking ~50s of
every `fetch_data.py` run — it makes ~119 sequential SEC EDGAR requests (7
companies x 17 XBRL tag-variants, deliberately throttled to stay under SEC's
10 req/s limit). But the underlying data is quarterly 10-Q/10-K filings, so
it's unchanged on ~89 of every ~90 days — the daily re-fetch was mostly
wasted work.

Now `fetch_hyperscaler_capex()` checks `hyperscaler_capex_cache.json`
(git-ignored — regenerable, not source of truth) first: if it exists and is
`CACHE_MAX_AGE_DAYS` (7) old, the cached result is returned in ~0s instead of
re-hitting SEC EDGAR. Verified via scratch timing: cold run 49.7s, warm run
0.00s with byte-identical output; also verified a >7-day-old cache is
correctly treated as stale and triggers a live re-fetch. Delete
`hyperscaler_capex_cache.json` any time to force an immediate refresh (e.g.
right after a hyperscaler earnings release, if you don't want to wait up to
7 days for the new filing to show up).

## World factor cards moved to Market Signal — 2026-11-19

The three "World Value / Quality / Small Cap vs World Cap-Weighted" cards
(sections below) are now the LAST cards on `market-signal.html`, no longer on
`longterm.html`. HTML and `renderFactorVsCapWeighted()` moved verbatim; the
render code sits in its own `<script>` after the page's main IIFE, so an early
return there cannot skip it. Same `LD.worldValue` / `worldQuality` /
`worldSmallCap` keys; sections below that say "Long Term Summary" for these
cards now mean Market Signal.

## World Small Cap vs World Cap-Weighted — 3rd Long Term Summary factor module, set up 2026-09-17

`longterm.html` now has a third factor-vs-cap-weighted card, "World Small
Cap vs World Cap-Weighted", alongside "World Value vs World Cap-Weighted"
and "World Quality vs World Cap-Weighted" (both below) — together the three
complete Dimensional's "3 dimensions of expected return" framework (small
cap / value / profitability) as live ratio charts, matching the same trio
already present as a drill-down under "Global Equities" on the YTD
Dashboard (see further below).

Also built on the shared `calc_factor_vs_capweighted()` /
`renderFactorVsCapWeighted()` helpers (see the Quality section just below
for why they're shared) — `calc_world_smallcap_vs_capweighted()` is a third
thin wrapper over the same helper.

- **Small cap leg**: `WSML.L` — iShares MSCI World Small Cap UCITS ETF USD
  (Acc) (ISIN IE00BF4RFH31), tracking the **MSCI World Small Cap Index**, the
  actual small-cap segment of the MSCI World IMI universe. Unlike IWVL/IWQU
  below, this is a genuine size-segment index fund, not a large-cap "factor
  tilt" product — the most direct match to Dimensional's small-cap dimension
  of the three. No SIX-listed version of this fund exists (checked via
  yfinance), so `WSML.L` (LSE) is used instead — same precedent as `EXUS.L`
  elsewhere in this dashboard. Still the same fund provider (BlackRock/
  iShares) and USD share class as `SWDA.SW`, so the ratio isn't muddied by
  an FX/domicile mismatch, only a different exchange than IWVL/IWQU's SIX
  listing.
- **Cap-weighted leg**: `SWDA.SW`, same benchmark as the other two cards.

## World Quality (Profitability proxy) vs World Cap-Weighted — 2nd Long Term Summary factor module, set up 2026-09-17

`longterm.html` also has a second factor-vs-cap-weighted card, "World
Quality vs World Cap-Weighted", alongside "World Value vs World
Cap-Weighted" (see below).

`fetch_data.py`'s `calc_factor_vs_capweighted(factor_ticker,
cap_weighted_ticker, note)` is now the shared helper behind both cards
(refactored out of what was `calc_world_value_vs_capweighted()`) — same
"single source of truth, no silent divergence" pattern as
`get_company_market_cap()` / `fetch_etf_holdings()`. `calc_world_value_vs_
capweighted()` and `calc_world_quality_vs_capweighted()` are now both thin
wrappers over it. `longterm.html`'s `renderFactorVsCapWeighted(data,
idPrefix, factorLabel)` is the equivalent shared render function (was
`renderWorldValue()`), called once per factor with its own DOM id prefix.

- **Quality leg**: `IWQU.SW` — iShares Edge MSCI World Quality Factor UCITS
  ETF (ISIN IE00BP3QZ601), tracking **MSCI World Sector Neutral Quality**
  (three equally-weighted criteria: high ROE, low financial leverage, stable
  earnings growth; sector-neutral vs parent MSCI World). Same fund family as
  IWVL (iShares Edge MSCI World Factor), same October 2014 launch, same
  0.25% TER — chosen for that consistency over Dimensional's own "High
  Profitability" ETFs (`DUHP` for US, `DIHP` for international), which match
  the strict Fama-French Profitability (RMW) definition more closely but are
  US-listed only with no single World-wide fund, so don't fit the SIX-listed
  iShares Edge family the rest of this section uses.
- **Cap-weighted leg**: `SWDA.SW`, same benchmark as the Value card, for the
  same fund-family/listing/share-class consistency reasons.

**Methodology caveat that must stay visible wherever this series is shown**
(`WORLD_QUALITY_METHODOLOGY_NOTE` in `fetch_data.py`, rendered under the
chart): MSCI Quality is used here as a **proxy** for the Fama-French/
Dimensional Profitability factor (RMW), not an exact match — Dimensional
defines profitability on operating profitability alone, while MSCI Quality
also folds in leverage and earnings stability. Never present this chart as
"the" academic profitability factor without that distinction, same spirit as
the Value card's Enhanced-Value-vs-Value-Weighted caveat below.

### Ticker bug found and fixed while verifying IWQU: `IWQU.L` was already in use, mislabeled

While confirming `IWQU.SW` for the Quality card above, verified via
`yfinance` that `IWQU.L` — already hardcoded elsewhere in the dashboard as
"Global Equities Ex-US (MSCI W ex USA)" (`data.js` / `fetch_data.py`'s
`MAIN_MARKETS`) and as "Intl Developed ex US" (`fetch_data.py`'s
`LONGTERM_MARKETS`) — is in fact the **same Quality Factor ETF**, not a
World-ex-US fund. Both of those rows had been silently showing Quality
Factor returns under an unrelated label (confirmed live: the Long Term
Summary's "Intl Developed ex US" row was showing 10 years of Quality
Factor's actual annualized returns). `tickerCcy`/`ccy` was also wrong
(`GBP`, when `IWQU.L`'s real currency is USD per yfinance) — a second,
compounding error in the CHF conversion for those rows.

Fixed by replacing `IWQU.L` with `EXUS.L` (USD) — Xtrackers MSCI World ex
USA UCITS ETF, confirmed via yfinance to be the actual "MSCI World ex USA"
fund — in both `MAIN_MARKETS` and `LONGTERM_MARKETS` in `fetch_data.py`, and
in `data.js`'s `MARKETS`. **Trade-off, decided with the user 2026-09-17**:
`EXUS.L` only launched in 2024, so it has ~2.5 years of history on Yahoo
Finance vs. the ~10 years `IWQU.L` (wrongly) had — the Long Term Summary's
"Intl Developed ex US" row will now show a correct 1-year return but "—" for
the 5/10/15/20-year columns until more history accumulates, rather than
continuing to show a decade of mislabeled Quality Factor data. No Irish/
Swiss-domiciled "World ex-US" UCITS fund with longer history was found
during this search (only US-domiciled alternatives like `IEFA`, which the
existing `LONGTERM_MARKETS` convention already excludes for withholding-tax
reasons) — if one surfaces later, swap it in for deeper history.

**Revised 2026-09-17, same day**: `EXUS.L`'s ~2.5yr history turned out to be
too short in practice (5/10/15/20yr columns all blank) — the user explicitly
asked to switch to `EFA` (iShares MSCI EAFE ETF) instead, accepting the
US-domicile withholding-tax drag (~15% on dividends) that `LONGTERM_MARKETS`
otherwise avoids, in exchange for a 25-year history (since 2001) and the row
actually being useful. This makes `Intl Developed ex US`/`EFA` a **deliberate,
named exception** to the "all ETFs are Irish UCITS" convention documented at
the top of `LONGTERM_MARKETS` in `fetch_data.py` — not an oversight. Also
note EFA tracks **MSCI EAFE** (Europe, Australasia, Far East), which excludes
**Canada** — a small but real difference from "MSCI World ex USA" (which
includes Canada). `EXUS.L` remains in place for `MAIN_MARKETS`/`data.js`
("Global Equities Ex-US (MSCI W ex USA)" on the YTD Dashboard), since that
row only ever needs 1yr + 52-week data, where its short history isn't a
problem — this EFA swap is scoped to the Long Term Summary only.

## Global Equities factor drill-down (Value / Small Cap / Quality) — YTD Dashboard, set up 2026-09-17, revised 2026-09-17

`index.html`'s YTD Dashboard originally listed the Value factor ETF
(`IWVL.SW`) as its own standalone `MAIN_MARKETS` row, and Small Cap
(`IUSN.DE`) as a separate standalone row elsewhere in the list. Both were
moved under the "Global Equities" (`ACWI`) row as a drill-down — same
▼-expand pattern already used for "US Equities (S&P 500)" → Nasdaq 100 /
Russell 2000, "Emerging Market Equities" → country breakdown, etc. — and
**Quality** (`IWQU.SW`) was added as a third item in the same drill-down, so
all three of Dimensional's non-cap-weighted "dimensions of expected return"
(small cap / value / profitability) now sit together under their common
cap-weighted parent instead of competing for space as top-level rows.

Implementation: a new `"Global Equities"` entry in `fetch_data.py`'s
`SUB_MARKETS` dict — `[("Value Factor", "IWVL.SW", "USD"), ("Small Cap",
"IUSN.DE", "EUR"), ("Quality Factor", "IWQU.SW", "USD")]` — flows through
the existing generic `SUB_MARKETS` batch-fetch/`calc_chf_returns()` loop, no
new calc logic needed (same mechanism as every other sub-market group). The
matching `data.js` entry sets `subMarkets` (three items, `weight: null` since
these are alternative style/factor slices, not a weight breakdown that sums
to the parent — same as Nasdaq 100 / Russell 2000 under S&P 500) plus
`subMarketsLabel: "Factor / Style"`, `subMarketsIcon: "📊"`, and
`subMarketsSource` text, so the drill-down header doesn't fall back to the
country-breakdown defaults ("Country" / 🌍 / "MSCI EM Index").

This is purely a display reorganization of the YTD Dashboard — each ETF's
own YTD/52W numbers are unchanged, and it's independent of the *relative*
Value-vs-cap-weighted / Quality-vs-cap-weighted ratio charts on the Long
Term Summary tab (`calc_factor_vs_capweighted()`, see above): those compare
IWVL/IWQU against SWDA over time; this drill-down just reports each ETF's
own performance like any other tracked market, one level down from "Global
Equities" instead of as a top-level row.

## World Value vs World Cap-Weighted — new Long Term Summary module, set up 2026-09-17

`longterm.html` has a new card, "World Value vs World Cap-Weighted", following
the same principle as the Mag7 concentration section (`mag7-block`) and the
SPY top-10 history chart: read what a megacap-adjacent factor/subset is doing
relative to its parent, as one clearly-labeled live line + methodology note,
not a from-scratch reconstruction.

`fetch_data.py`'s `calc_world_value_vs_capweighted()` computes the ratio of
two live ETF prices, monthly, rebased to 100 at the first common month:

- **Value leg**: `IWVL.SW` — iShares Edge MSCI World Value Factor UCITS ETF
  (ISIN IE00BP3QZB59), tracking the **MSCI World Enhanced Value Index**.
- **Cap-weighted leg**: `SWDA.SW` — iShares Core MSCI World UCITS ETF (ISIN
  IE00B4L5Y983), the standard cap-weighted MSCI World benchmark. Picked over
  a generic "any MSCI World ETF" because it's the same fund family
  (BlackRock/iShares), same SIX listing, same USD share class as IWVL.SW —
  avoiding cross-provider tracking noise and any FX/domicile mismatch in the
  ratio.

Unlike `calc_spy_top10_history_approx()`, this needs no reconstruction —
both legs are live ETF prices going back to IWVL's 2015 SIX inception, so the
ratio is exact, not an approximation.

**Methodology caveat that must stay visible wherever this series is shown**
(`WORLD_VALUE_METHODOLOGY_NOTE` in `fetch_data.py`, rendered under the chart
by `longterm.html`'s `renderFactorVsCapWeighted()`, see the Quality section
above for why this is now a shared function): IWVL tracks MSCI World
**Enhanced** Value — a concentrated ~400-name selection out of the ~1,500-name
MSCI World universe, cap-weighted within that selection — which is NOT the
same as MSCI World **Value Weighted** (which re-weights the FULL MSCI World
universe by value score instead of selecting a subset). The two indices can
diverge meaningfully; never present this chart as "the" academic value
factor without that distinction.

## Vol & Options page — generated by another repo, changed 2026-12-08

The "Vol & Options" nav entry on every page opens `vol-options.html`, a
static snapshot of the last data run. It replaced the direct link to the
Streamlit app (`https://market-vol-dashboard.streamlit.app`), whose wake-up
could take minutes; the page's "Rafraîchir les données" button still opens it.

`vol-options.html` is generated and pushed here by the daily workflow of the
app's own (private) repo — do not edit it by hand, it would be overwritten.
Its nav bar is a copy kept in that repo (`scripts/build_static_page.py`,
`NAV_LINKS`): update it there when a page is added or renamed here.

## Anthropic (ANT) added to the Mag7 free-float card — set up 2026-11-19

Anthropic listed on Nasdaq on 2026-11-19 (IPO $83, opened $111.50, ~980M
shares sold, $81.3bn). Added to `MAG7_BASELINE` with `live_float: True`,
exactly like SpaceX: live price × float shares, total = price ×
`impliedSharesOutstanding` (~13.09B; `sharesOutstanding` 7.43B counts one
class only). Unlock schedules are now generic (`FLOAT_UNLOCK_SCHEDULES`,
`scheduled_float_pct(ticker)`); `ANT_UNLOCK_SCHEDULE` holds only the IPO
point (7.5 %): founders and > 0.5 % holders are locked 365 days, others
(incl. employees) released in stages over 180 days with 10 % tradable on
day one, but the tranche sizes are not public — EXTEND it once known. The
$26bn concurrent private placement (~313M Class N shares to Google,
Nvidia, AMD, Broadcom, Micron, Microsoft, TSMC; total raised $107.3bn) is
NOT free float: strategic holders, as in MSCI / S&P rules. Total uses basic shares (~$1.29T),
not the press's "$2tn" fully diluted figure (NZZ, Yahoo, Fool). The
legend adds "~$x T fully diluted" = live price × `diluted_shares` (18.14B,
CNN, constant — Yahoo has no diluted count; `dilutedT` in `LD.mag7.stocks`,
legend only, never in the float cap or totals). At IPO day: float 7.4 %
(yfinance floatShares 966M), float cap $0.10T, card total $21.4T.
- **ⓘ bubble** next to the name (`FLOAT_MILESTONES` in fetch_data.py →
  `floatMilestones` per stock, `ffInfo()` in longterm.html): expected
  free-float calendar (IPO, greenshoe ~147M by ~19.12.2026, 180-day staged
  release to ~18.05.2027, 365-day lock-up ~19.11.2027, strategic holders not
  float). Display only, not used in the calculation. Hover / tap; under
  600 px it is pinned to the viewport (`position: fixed`, 16 px gutter).
  SpaceX has one too (`FLOAT_MILESTONES["SPCX"]`, added 2026-11-19), a
  hand-written summary of `SPCX_UNLOCK_SCHEDULE` — keep the two in sync.

## SPCX (SpaceX) free float — now modeled via unlock schedule, set up 2026-08-10

`fetch_data.py`'s `SPCX_UNLOCK_SCHEDULE` anchors SpaceX's free float
calculation on a reconstructed IPO lock-up unlock schedule (free float % of
shares outstanding at a series of milestone dates, linearly interpolated by
`spcx_scheduled_float_pct()`), because yfinance's `floatShares` field for
SPCX reports roughly half the real number — the same kind of share-class
undercount bug already found and fixed for `sharesOutstanding` (see
`fetch_live_float_cap()` in `fetch_data.py`).

This replaces the earlier fixed `SPCX_IPO_FLOAT_SHARES` constant
(555,555,555 shares, the IPO offering size), which was always going to go
stale once the 2026-08-04 lock-up expiry started legitimately releasing
more shares into the float — the schedule now models that release over
time instead of freezing free float at the IPO number.

**Caveat**: the schedule's dates/percentages were reconstructed from a
third-party infographic (Boyan Girginov, sourced to SpaceX's SEC prospectus
filed 17 June 2026), not read directly from a primary filing — the source
chart itself calls the figures approximate. Treat it the same way as the
ACWI stockanalysis.com fallback or the SPY top-10 history chart: a
clearly-flagged approximation, not ground truth. If a more authoritative
source (real trading volume, secondary-sale disclosures, an actual SEC
Form 4/144) becomes available, update `SPCX_UNLOCK_SCHEDULE` in
`fetch_data.py` accordingly — especially around Musk's Day-366 stake
unlock (~2027-06-12), the single biggest jump in the schedule.

## ETF holdings-derived weights (MSCI ACWI country weights, S&P 500 top 10) — set up 2026-07-23

`fetch_data.py`'s `fetch_etf_holdings(ticker)` is the shared source of truth
for both features below (same "single utility, no silent divergence"
pattern as `get_company_market_cap()` for the Mag7 tabs). It downloads each
fund's own official daily holdings file, with a fallback if that fails:

- **ACWI** (MSCI ACWI country weights, Long Term Summary tab): primary
  source is iShares' own "Data Download" CSV on the ACWI product page
  (ishares.com), which includes a per-holding `Location` field. Fallback:
  `stockanalysis.com/etf/acwi/holdings/` — this fallback has **no**
  per-holding country field, so in fallback mode country is instead
  inferred per-ticker via yfinance for the top 100 holdings by weight, with
  the remainder bucketed as "Other / unclassified" — a clearly-flagged
  approximation (see `acwiCountryWeights.source` in `live_data.js`: only
  `"ishares"` is the real MSCI methodology, `"stockanalysis"` is the
  degraded fallback).
- **SPY** (S&P 500 top 10, new Long Term Summary module): primary source is
  State Street's own daily holdings xlsx on ssga.com
  (`holdings-daily-us-en-spy.xlsx`). Fallback:
  `stockanalysis.com/etf/spy/holdings/`.

Both replace what used to be hardcoded static tables in `longterm.html`;
weights are now recalculated fresh from live holdings on every run. If
either official source fails or changes format, `fetch_etf_holdings()` logs
a clear `⚠` warning and falls back to stockanalysis.com rather than failing
silently.

**MSCI ACWI country weights measure free-float-adjusted weight per the
official MSCI (index provider) / S&P DJI methodology**, as implemented by
the iShares MSCI ACWI ETF — not an in-house approximation — whenever
sourced from ishares.com (the primary path).

## S&P 500 top-10 "weight evolution over time" chart — reconstructed approximation, set up 2026-07-24, revised 2026-07-24

There is no free, authoritative dataset of the S&P 500's actual historical
top-10 combined weight (real constituents and their weights both changed
over time — e.g. NVDA's real weight was ~0% a decade ago). Rather than
either building that from scratch (would take years of our own daily
snapshots to accumulate) or silently faking it, `fetch_data.py`'s
`calc_spy_top10_history_approx()` reconstructs a labeled approximation —
and critically, it lets the top-10 MEMBERSHIP float per date rather than
holding it fixed to today's names (an earlier revision of this feature did
fix it to today's top 10 projected backward; the user explicitly asked for
"pas forcément les top 10 d'aujourd'hui", so it was redesigned):

For each of TODAY's ~500 SPY constituents (all of `fetch_etf_holdings`'s
holdings, not just the top 10), approximate its market cap at a past date
`t` as `weight_i(today) × Close_i(t)/Close_i(today)` — today's known weight
(a proxy for today's market cap) scaled by that company's own price move
since. At each date, rank all ~500 by this approximate cap and sum
whichever `SPY_TOP10_N` (10) come out largest THAT DATE:

```
weight_pct(t) = Σ_{i ∈ top10 at t}[weight_i(today) × Close_i(t)/Close_i(today)]
                 ────────────────────────────────────────────────────────────
                 Σ_{i ∈ all ~500}[weight_i(today) × Close_i(t)/Close_i(today)]
```

The unknown absolute scale (today's total S&P 500 market cap) cancels out
entirely since it's only ever used as a top-10-sum / all-sum ratio — no
divisor or index level is needed at all, unlike the original design. This
is **not** an exact historical reconstruction: (a) the universe is capped
at today's ~500 constituents, so a company since removed from the index
(bankruptcy, M&A, relegation) can't be counted even if it was genuinely
top-10 at some past date (survivorship bias); (b) each company's share
count is assumed roughly constant, ignoring buybacks/issuance, which tends
to understate historical weight for buyback-heavy names like AAPL, META,
GOOGL. Both caveats are surfaced in the dashboard itself via
`spy.historyNote` (== `SPY_TOP10_HISTORY_METHODOLOGY_NOTE` in
`fetch_data.py`), rendered directly under the chart in `longterm.html`'s
`renderSpyTop10History()` — never presented as ground truth.

This superseded two earlier designs: (1) appending one row per top-10
symbol per day to `spy_top10_history.csv` and charting 10 individual
lines — 100% accurate but only had ~2 days of real history and would have
taken years to become chart-worthy; (2) projecting today's fixed top-10
names backward via `Σ_i weight_i(today) × Close_i(t)/Close_i(today) ×
GSPC(today)/GSPC(t)` — simpler (10 tickers instead of ~500) and
self-calibrating exactly at t=today, but silently assumed today's top-10
names were always the top-10, which the user flagged as misleading for a
10-year chart (e.g. it would show NVDA back near its current ~8% weight
a decade ago, when NVDA wasn't even close to top-10 then).
