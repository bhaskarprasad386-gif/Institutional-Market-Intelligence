# Fundamental sector facts connector

The daily EOD build refreshes sector-catalysts-latest.json using public NSE RSS discovery plus optional authorized normalized facts. The research CI probes public RSS without credentials and uploads a diagnostic snapshot. It does not deploy the website.

## Authorized facts

Configure CATALYST_FACTS_URL and CATALYST_FACTS_TOKEN as repository secrets only after securing access and redistribution rights. The endpoint returns a JSON object with a records array. No raw reports or private data are accepted for public output. A verified=true field represents the upstream provider's assertion; the application does not independently validate the underlying financial filing.

All records require kind, source, source_url (HTTPS), published_at and observed_at (timezone-aware), metric, period, unit, rights=PUBLIC_FACTS, verified=true. Stock facts require symbol. Use stable event_id across duplicate reports. Source values, identifiers, reporting periods and metrics must be normalized upstream.

* EPS_REVISION / TARGET_REVISION: numeric old/new comparable values.
* RATING_REVISION: old/new supported rating labels.
* GUIDANCE_REVISION / EARNINGS_SURPRISE: old/new comparable values and favorable_direction=HIGHER or LOWER.
* EARNINGS_GROWTH / ORDER_BOOK_GROWTH: old/new comparable YoY percentage growth rates, unit=PCT, comparison_basis=YOY_GROWTH_RATE.
* PROMOTER_NET_PURCHASE / INSTITUTIONAL_DISCLOSED_NET_PURCHASE / BULK_BLOCK_NET_PURCHASE: actor, signed net_value, unit=INR, transaction_basis=DISCLOSED_NET_BUY_MINUS_SELL; use same reporting window and actual disclosed buy-minus-sell values. Do not assume every transaction was a purchase.
* GLOBAL_SECTOR_RETURN: mapped sector, value, unit=PCT, period=5_SESSIONS; comparable, timestamped closing return.

Missing or conflicting evidence is unknown, never a buy signal. Current NIFTY50 stock classification limits coverage; full point-in-time sector classification is still required. No automatic extraction of numerical values from filings, direct foreign-broker authentication, or full FII/DII flow aggregation is supplied by this connector. No historical fundamental facts are currently available for a predictive backtest.

## Lead–lag research

Sector lead–lag evaluates dated membership only. Samples are spaced at least 17 sessions, labels are purged at split boundaries, and pairs are chosen in development only. Validation and holdout report null if too few trigger/control observations exist. This is an exploratory comparison, not a causal model or probability. The previously examined archive cannot serve as fresh independent certification.
