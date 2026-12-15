# Positional RSI Pro — EOD research foundation

Five independent engines: RSI30 watch, RSI30+RS20, RSI30+RS5+RS20, RSI30+RS20+RS60, and RSI (40/30/25 crossing)+monthly support+delayed short covering+RS20. No order API. UI groups matching engines by symbol; stable signal identifiers are emitted. The daily NIFTY 50 workflow builds the JSON snapshot and publishes it with the website. No synthetic or unadjusted RSI setups are permitted when review evidence is missing.

## Required review manifest (not supplied yet)

Create config/positional-rsi-reviewed.json after validating the data against official NSE sources. Do not copy the example as actual evidence. Fields:

- calendarSource: source URL; calendarVerifiedThrough: ISO date covering the full current trading week; sessions: sorted unique official session dates covering cash history and upcoming sessions.
- indexSource: official source URL; indexVerifiedThrough: ISO date; indices: map of exact index names (including NIFTY 50) to date: positive close mappings. Every comparison requires identical session windows.
- stocks: map by current constituent symbol, each with source, verifiedFrom, verifiedThrough, sectorIndex, actions array. Each split/bonus event has date, kind SPLIT or BONUS and multiplicative priceFactor (e.g. 0.5 for 1:1 bonus); demerger uses RESET and starts a new warm-up. Review every symbol, even those with no actions.

Example structure (illustrative only): 
```json
{"calendarSource":"","calendarVerifiedThrough":"","sessions":[],"indexSource":"","indexVerifiedThrough":"","indices":{},"stocks":{}}
```

Current cash archive may lack historical low/open values; support is not inferred from closes, and no next-session fill is invented. The scanner conservatively requires 52 completed weeks; this is a new quality gate, not claimed to reproduce the old 2022–2026 ledger exactly. Sector proxy mapping, exact historical short-covering contract selection, RSI warm-up and crossing deduplication need replay parity verification before activation. Corporate-action review is an explicit upstream trust requirement, not automated independently verified data. Historical membership is not solved by current constituents.

## Remaining activation work
Automated official sector index and trading calendar ingestion, verified corporate action registry with effective dates and OI normalization, audited backtest parity, durable next-open execution/target ledger, 6-month and 365-day tracking, Telegram outbox with deduplication and explicit opt-in. No Telegram credentials or brokerage integration included. Research only.

Run: python scripts/nse/build_positional_rsi.py
Tests: python -m unittest discover -s tests -p 'test_*.py' -v

## Batch 2: input ingestion
The daily job now pulls official dated index closes into public/data/nse-index-eod, newest missing sessions first, six requests per run. Run `python scripts/nse/fetch_positional_indices.py --limit 30 --window 100` for bounded manual backfill. Coverage is reported, no missing data is imputed. The scanner reads this archive instead of requiring manually embedded index prices. It requires an independently reviewed NSE trading calendar reconciled against all cash archive dates; observed dates alone do not establish holiday coverage. Current reviewed stock records additionally require sectorSource and a source URL on each effective corporate action. The import command `python scripts/nse/import_positional_actions.py actions.csv --source https://www.nseindia.com/companies-listing/corporate-filings-actions --from-date YYYY-MM-DD --through YYYY-MM-DD` creates review candidates only, not a verified registry. Official export must be supplied; automated corporate action download and full coverage review remain pending. Cash collector now preserves open/high/low on newly fetched dates; old archives still need OHLC backfill. No changes to signal thresholds or order policy. Public-data publication rights should be reviewed before broader redistribution.

## Batch 3: forward tracking and OHLC enrichment
The bounded OHLC backfill downloads at most four missing dated reports per daily run, prioritizing the latest 650 cash sessions. It writes separate compact sidecars, reconciles original close, validates OHLC bounds and rejects conflicts rather than rewriting original cash or inventing prices. Coverage describes present current-constituent rows, not historical membership completeness. Older sessions and removed constituents may need separate backfill. The existing cash and sector archives remain independent.

The forward research ledger groups same-symbol, same-confirmation-date matches, preserves stable IDs, rejects revisions for review, and uses only the exact next scheduled NSE opening price. A missing entry is not replaced by another day. Daily close targets are evaluated separately for 6 calendar months and 365 days, with gross cost recovery, intraday coverage and minimum return from entry. A split/bonus adjusts subsequent prices to the entry basis; a demerger or missing close stops evaluation. No brokerage execution, dividends or costs are assumed. Existing entries are preserved if review is unavailable. The ledger does not backfill missed signals or certify historical parity; validated corporate-action and calendar manifests, operational run verification and replay remain required. No new strategy thresholds.

## Batch 4: offline historical parity gate
Run `python scripts/nse/replay_positional_parity.py --reference Sector_Deep_Audit_Trade_Ledger.csv --bundle normalized-research-input.json --asof 2026-12-11 --output parity-report.json`. Supply the previous audited CSV locally; the user archive is not committed to the public repository. The normalized bundle has `sessions`, `calendarVerifiedThrough`, `universeMode: FIXED_RESEARCH_UNIVERSE`, `stocks`, `history` (symbol -> dated cash rows), `indices` (index -> date -> close), `review` (symbol -> independently reviewed manifest record), and `futures` (session -> futures rows). Preparation and verification of this bundle remains required. Replay slices cash history at every confirmation date and uses the actual scanner and target tracker. It compares per-engine signal/confirmation dates, RSI level/value, entry date/raw opening price and all 365-day target statuses/dates. Missing input, missing signals, extra signals and field mismatches are distinct; no count-only match is accepted. Reference scope is fixed historical research, not survivorship-bias-free. The command exits nonzero on mismatch and hashes input files for reproducibility. Even exact research parity does not authorize activation. The daily snapshot remains research-only and explicitly marks production parity uncertified.

Preliminary independent audit of the prior CSV against the supplied 2022–2026 yearly equity archives found raw opening price disagreements (8/77 baseline RSI30 and 9/38 support+SC+RS20 entries). This is a diagnostic, not full production replay; the corporate-action list and calendar need independent verification, and conflicting source records must be reconciled before historical accuracy claims are reused. Repository cash history begins 2024-06-03, which does not cover the entire historical benchmark.

## Batch 5: normalized source bundle and fresh research report
The new `build_positional_research_bundle.py` reads local dated NSE cash, OHLC sidecar, index and futures archives with an explicit fixed universe JSON and reviewed calendar/actions manifest. It validates session coverage, preserves missing data, hashes source files, and reports per-stock OHLC and review gaps. It refuses a requested start before available cash history. The new `fresh_positional_backtest.py` takes explicit start, last signal session and observation cutoff; it reuses production scanner evaluation and target tracking without importing any old signal list. Results separate 6 calendar months and 365 days, win/fail/pending/review, decided accuracy, all-signal hit proportion, full-horizon mature accuracy, distinct stocks and target duration. No forced match to old results. Research files must not be published under public/. A complete 2022–2026 bundle with pre-2022 warmup, reviewed actions, calendar and full index/F&O history remains required to produce comparable results. No real historical run or corrected percentages claimed in this batch.

Example local commands (paths must exist):
```sh
python scripts/nse/build_positional_research_bundle.py --universe local/universe.json --review local/review.json --cash-root local/cash --index-root local/index --fo-root local/fo --ohlc-root local/ohlc --from 2022-01-03 --asof 2026-12-11 --output local/research-bundle.json
python scripts/nse/fresh_positional_backtest.py --bundle local/research-bundle.json --from 2022-01-03 --through 2026-12-10 --asof 2026-12-11 --output local/fresh-backtest.json
```
