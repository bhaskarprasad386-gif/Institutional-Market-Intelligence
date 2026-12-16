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

## Batch 6: independent weekly RSI 35 family
Five new experimental engines preserve the original five identifiers and legacy parity scope. Weekly RSI35 triggers only on previous completed weekly RSI >= 35 and current completed weekly RSI < 35; no rounding, midweek entry or repeated below-threshold signal. The four weekly variants use exactly the same RS20, RS5+RS20 and RS20+RS60 rules as RSI30. The fifth is a separate RSI35 + monthly support + delayed same-contract short covering + RS20 research variant using the existing support and confirmation policy. The original mixed 40/30/25 support engine remains unchanged in threshold definition; comparison labels that pair as mixed, not like-for-like. Fresh replay covers ten engines, reports six-month/365-day outcomes with separate denominators, and splits exact symbol/signal/confirmation overlap into shared and exclusive cohorts. RSI35 watch is excluded from the forward entry ledger, as is RSI30 watch. Same-symbol same-confirmation setups are grouped, and any revision to an already registered signal set requires review rather than rewriting history. UI labels RSI35 experimental and allows family filtering. No Telegram delivery or activation is authorized. These thresholds are research hypotheses, not validated improved returns; actual historical data and corrected backtest execution remain outstanding.

## Batch 7: private yearly archive importer
The historical user-supplied EQUITY_YYYY.zip, INDEX_YYYY.zip and FNO_YYYY.zip layouts can now be imported directly with streaming standard-library CSV parsing, exact symbol/sector universe, archive SHA-256, date cutoff and normal-market stock futures filtering. Conflicting same-symbol/date equity bars, index values and same-contract futures records are quarantined, not silently selected; identical records deduplicate. The 52-week-high marker is diagnostic, not proof of regular trading. Observed cash dates are not treated as an independently verified trading calendar. A candidate has no approved sessions or action review. An explicit reviewed calendar and every stock's action/sector review must be supplied to prepare a replay bundle. Missing records remain missing, and the earlier 52-week warmup continues to apply. User archives and generated bundles are private local inputs, not committed to GitHub. Example: `python scripts/nse/import_positional_history.py --root local/archives --universe local/universe.json --asof 2026-12-11 --output local/candidate.json`. For a research bundle add `--review local/review.json --from 2022-01-03`. No actual corporate-action certification or 2021 archive is supplied by this code.

Historical import now retains NIFTY 50 opening and closing values. Replay adds target-specific benchmark return and stock excess return on the first target hit date, or last observed date when not hit. Missing benchmark coverage is explicitly unavailable, never zero-filled. Fresh summary adds failed-target actual loss count at deadline, observed later gross cost touch (not an exit simulation), unknown intraday recovery coverage, and benchmark outperformance counts. A futures contract conflict quarantines that stock/session's contracts rather than silently substituting a farther expiry. No performance claim or alert activation is made.

## Interpreting replay readiness

For each strategy, target and horizon, one stock on one confirmation date counts as one entry even if signal dates differ. The readiness matrix reports the number of distinct entries with a deadline on or before the observation cutoff and a HIT or NOT_HIT outcome. Coverage divides that count by all distinct entries for the strategy. Only those decided, deadline-reached entries contribute to stock and date diversity. An early hit still counts in decided accuracy. It contributes to readiness once its deadline passes.

The existing minimums are 30 such entries, 80% event coverage, 10 stocks and 10 confirmation dates, with no unresolved target reviews. Raw accuracy, Wilson bounds and sample sizes use signal rows and can include correlated observations. The overall overlap summary preserves signal-date detail in uniqueSignalEvents and groups by stock and confirmation date in uniqueStockEvents. Readiness never authorizes orders.

## Losses by exit and holding period

Each target in the research ledger now captures its path through the first qualifying close, or the last observed session if still open. A close-based exit includes that session's low. The calculation uses split and bonus adjusted prices relative to the simulated entry open. Both worstCloseLossPct and worstIntradayLossPct are signed losses from entry, capped at zero. They do not measure declines from an intervening peak. An incomplete or inconsistent high/low series leaves intraday loss unknown. An earlier hit retains its complete path if a later session is missing.

firstLosingClose records the first close below entry. firstCloseRecovery requires a subsequent close at or above entry. An earlier touch or an intraday bounce cannot establish this recovery. The old failedTargetLaterCostTouch field still measures a touch on any session after entry.

Within each strategy, horizon and target, matureLossProfile groups deadline-reached HIT and NOT_HIT outcomes by stock and confirmation date. A HIT uses the actual qualifying close return. A NOT_HIT uses the last available close through the deadline, which can still be profitable. Conflicting risk or exit values exclude that event and block readiness. Counts of observed exits, close paths, winning close paths and intraday paths identify the available samples. negativeExitPct divides negative exits by observed exits. An empty denominator yields null. These are gross simulated returns without costs, dividends, slippage or a stop-loss rule. No entry filter changes.

## Sector filter audit

The fresh replay includes sectorFilterAudit for the weekly RSI30 and RSI35 watch populations. For each target and holding period the audit applies four existing sector strength rules to the same confirmation events. RS20, RS5 plus RS20, RS20 plus RS60, and all three require strictly positive readings. Missing or nonfinite required inputs go to unknown. Outcomes never participate in selection.

The report separates immature, review and conflicting events before measuring results. Duplicate confirmations on the same stock and date count once. Each rule reports kept, excluded and unknown entries, both overall and by confirmation year. Events show the underlying observations and selection decisions. The excluded group shows both negative exits avoided in this sample and winners missed. Compare rates and sample sizes because removing most entries can reduce raw loss counts mechanically. Repeated stocks and overlapping holdings can be dependent.

The default large loss threshold is a 10% decline from entry through the target close or deadline. Missing intraday paths are excluded from loss-path percentages and from both winner subgroups. This is a diagnostic label only. No stop order, ranking, filter activation or out-of-sample validation is implied.

For an older private ledger, run the following command outside public output directories.

```bash
python scripts/nse/positional_filter_audit.py --ledger local/Sector_Deep_Audit_Trade_Ledger.csv --asof 2026-12-11 --loss-pct 10 --output local/sector-filter-audit.json
```

The legacy adapter covers strategy 2 weekly RSI30 and 365 days only. It uses same-date sector fields and reported drawdown_pct, validates maturity against the supplied cutoff, and requires all three target rows. It does not reconstruct OHLC or certify the legacy data. Keep ledger inputs and event reports private.
