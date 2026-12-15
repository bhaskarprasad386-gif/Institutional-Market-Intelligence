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
