# Private positional research operations

This is a runbook for an authorized operator on a persistent Linux filesystem. It does not provision a server or grant data rights. Do not run automated archive acquisition until the provider access restriction is resolved. Do not copy private records into the Git repository or public Pages build.

## One-time preflight

From a checkout of the reviewed research branch, using the intended unprivileged service account:

```bash
umask 077
WORK="$HOME/positional-private"
python scripts/nse/positional_private_preflight.py --workspace "$WORK" --initialize
```

The preflight validates ownership, mode, separation from the checkout, a configurable 5 GiB minimum free-space reserve and the atomic hard-link primitive. The reserve is not a full archive size estimate. Check disk capacity and backup policy separately.

## Offline historical import

Place lawfully obtained official cash CSVs in `$WORK/raw/cash/` and FO CSV/ZIP files in `$WORK/raw/fo/`, preserving original date-bearing filenames. The existing baseline is copied to a separate normalized archive without overwriting existing recovered files.

```bash
umask 077
python scripts/nse/positional_recovery_batch.py --base public/data --workspace "$WORK" --offline-only
python scripts/nse/positional_recovery_plan.py --root "$WORK/normalized" --output "$WORK/reports/recovery-plan.json"
python scripts/nse/positional_backtest.py --root "$WORK/normalized" --output "$WORK/reports/backtest.json"
```

Review recovery checkpoint, missing sessions, import conflicts and chronological coverage before interpreting performance. The provider 403 stop remains in effect for online recovery. Do not change the source route or bypass provider access controls.

## Current EOD private master

Use a same-session hash-matched EOD bundle from an authorized local checkout and reviewed normalized disclosure files, each a JSON object with a records array. No automatic ownership acquisition is included.

```bash
umask 077
python scripts/nse/positional_private_master.py --root public/data --output "$WORK/reports/private-master-YYYY-MM-DD.json" --holdings "$WORK/disclosures/holdings.json" --transactions "$WORK/disclosures/transactions.json" --deals "$WORK/disclosures/deals.json" --authorize-storage
```

Replace the date placeholder with the bundle's actual market date. The original report is immutable. No private report is published or automatically turned into an order. An unmatched bundle or missing disclosures cannot qualify a full private watch.

## Prospective tracking

Only after a current-session valid EOD bundle is available and storage authorization is confirmed:

```bash
umask 077
python scripts/nse/positional_prospective.py --root public/data --archive "$WORK/candidate-observations" --authorize-storage
python scripts/nse/positional_prospective.py --root "$WORK/normalized" --archive "$WORK/candidate-observations" --evaluate --output "$WORK/reports/candidate-outcomes.json" --authorize-storage
```

The normalized archive must contain every relevant later trading session; a stale index cannot produce valid matured outcomes. The ledger preserves first observations and rejects unmatched bundles. No scheduler is installed by these commands. Validate archive continuity, independent backups and restore before scheduling. Research results are not production certification.

## Backup and restored-copy byte verification

Stop **all** archive writers first, including the private master and prospective capture jobs. The backup utility also acquires the recovery lock. Use an owner-only destination parent on a separately approved backup filesystem, outside the repository and outside the live workspace.

```bash
umask 077
BACKUP_PARENT="$HOME/positional-backups"
mkdir -p -m 700 "$BACKUP_PARENT"
DEST="$BACKUP_PARENT/backup-$(date -u +%Y%m%dT%H%M%SZ)"
python scripts/nse/positional_private_backup.py --source "$WORK" --destination "$DEST" --authorize-storage
python scripts/nse/positional_private_backup.py --destination "$DEST" --verify-only
```

The copy includes the raw, normalized, disclosure, candidate and report directories plus recovery checkpoints and any existing provider-access stop marker. A manifest is written only after the source and copied file inventories match. Missing, changed and extra inventoried files fail verification; never reuse an incomplete destination. A same-disk copy is not disaster recovery. Verify the independently restored copy with the same verify-only command, then run the offline inventory and backtest against its normalized archive. Do not overwrite the live workspace to test restoration. No external backup destination or automatic schedule is configured.

## Daily synchronization and reviewed session continuity

Use the refreshed local baseline checkout and repeat the offline-only recovery command. The merged index is rebuilt atomically before inventory; new baseline dates and privately recovered dates remain visible, and existing private session files are not overwritten. No automatic network download or provider unblock is implied.

Prepare a reviewed calendar JSON containing `verified: true`, `complete_session_scope: true`, `segment: "NSE_EQUITY_FO"`, inclusive ISO dates `from` and `to`, ordered unique actual `sessions`, official HTTPS `source_url`, `source_sha256` and timezone-aware `reviewed_at`. The reviewer must account for exchange holidays and special sessions. The digest and review flags are attestations, not independent proof. Do not generate sessions from weekdays alone.

```bash
python scripts/nse/positional_calendar_integrity.py --root "$WORK/normalized" --calendar "$WORK/disclosures/reviewed-calendar.json" --output "$WORK/reports/calendar-continuity.json"
python scripts/nse/positional_prospective.py --root "$WORK/normalized" --archive "$WORK/candidate-observations" --evaluate --calendar "$WORK/disclosures/reviewed-calendar.json" --output "$WORK/reports/candidate-outcomes.json" --authorize-storage
```

Calendar-gated evaluation fails before replacing its output on detected gaps or insufficient reviewed range. Without a calendar, prospective reports remain explicitly unreviewed for continuity. No calendar source file, persistent scheduler, or live workspace is installed by this repository change.

## Repeatable private daily operation

After initialization and lawful local delivery of raw reports (no network acquisition by this command), run:

```bash
umask 077
python scripts/nse/positional_daily_private_sync.py --repo . --workspace "$WORK" --authorize-storage
```

Optionally pass `--calendar "$WORK/disclosures/reviewed-calendar.json"` for reviewed continuity evidence. A successful sync with incomplete inputs returns `SYNC_COMPLETE_RESEARCH_GAPS`, not production readiness. The report is stored at `$WORK/reports/daily-archive-sync.json`. A pre-existing source-access block is respected; online acquisition is never resumed by this operation. The normalized cash archive is supplemented only when the original stock/date/close matches, and a baseline conflict stops the operation. Legacy derivatives sessions before 8 July 2024 require lawfully obtained legacy files; they are not requested from the UDiFF URL.

This operation must be run on a real persistent, private filesystem. Do not configure a recurring job in an ephemeral GitHub runner. The existing separate index-trading VPS is not selected or modified by this runbook. Before scheduling, confirm storage capacity, filesystem ownership, source permissions, retained backups and a successful local execution.

## Independent project boundary and recovery checklist

This workspace, scheduler, backup destination and any future host must be dedicated to Institutional-Market-Intelligence. Do not use the separate Algo-trading repository, broker credentials, VPS, services or storage.

After an offline sync, generate the exact pending file checklist:

```bash
python scripts/nse/positional_recovery_checklist.py --workspace "$WORK"
```

Optional reviewed calendar input adds wholly missing trading sessions. The checklist distinguishes local files awaiting import/review, duplicate inputs, legacy-format FO reports and access-review-required downloads. It contains filenames and official report-page references, not raw exchange data or confirmation that a file is downloadable. The research CI artifact also contains a baseline checklist with the previous HTTP 403 restriction explicitly retained. No source access attempt is made.

## Dedicated-host scheduler templates (not installed)

The supplied `ops/systemd/imi-private-sync.service` and `imi-private-sync.timer` are templates for a **separate, explicitly selected Linux host only**. They must never be installed on the Algo-trading VPS. Proposed paths are `/opt/imi-research/checkout` and `/var/lib/imi-research`, with a dedicated unprivileged `imi-research` account. The service checks the exact configured Git origin, clean tracked checkout and non-root execution before synchronization. These checks are guardrails, not proof of physical host identity.

After a dedicated host is selected, its operator must review storage capacity, provision the account and checkout, initialize the workspace under that account, and successfully run the dedicated sync entry point before installing the two templates. No automatic server provisioning or systemd installation is performed by CI.

The proposed timer runs Monday–Friday at 20:00 IST, with missed-run catch-up disabled. It is an **offline import** schedule, not an NSE acquisition schedule and not an exchange-calendar detector. It requires a separately refreshed, reviewed checkout and authorized source files delivered locally; it never pulls Git changes or issues market-data requests. The service has a private network namespace, a read-only system tree except for its private workspace, and initial CPU/memory/task limits (50% of one CPU, 1 GiB, 32 tasks). These limits require real host profiling and may need adjustment.

On the dedicated host only, after manual acceptance, review the units with `systemd-analyze verify` and the calendar expression with `systemd-analyze calendar 'Mon..Fri *-*-* 20:00:00 Asia/Kolkata'`. A passing unit syntax check does not prove runtime capacity or data availability. Do not enable the timer until the independent host and archive permissions have been confirmed.

## Storage capacity measurement

Before allocating storage on the independent host, measure the actual dated JSON files in the checkout:

```bash
python scripts/nse/positional_storage_capacity.py --base public/data
```

After workspace initialization, also pass `--workspace "$WORK"` to measure bytes still needed for the seed and compare them with filesystem free space plus the configurable reserve. Daily private sync now rejects insufficient seed capacity before import. The lower bound excludes raw recovery files, missing historical options and sectors, indexes, filesystem overhead, checkout, backups, and working memory. It is not a purchase recommendation or a full recovered-archive estimate. Measure actual authorized sample files before sizing the complete archive. CI generates only an aggregate capacity report without downloading market data.

## Reviewed options-session repair

If a normalized options file is corrupt or differs from the validated raw report, ordinary sync stops for review rather than overwriting it. Stop all private archive writers and independently verify the date, source permission and report completeness. Record SHA-256 digests of the exact existing normalized file and authorized local raw report. Then run:

```bash
python scripts/nse/positional_option_repair.py --workspace "$WORK" --raw "$WORK/raw/fo/2026-12-11.csv" --day 2026-12-11 --expected-old-sha256 REVIEWED_OLD_HASH --expected-source-sha256 REVIEWED_RAW_HASH --authorize-repair
```

The date and filename are illustrative; replace them and both hashes with reviewed values. A hash is a byte-identity check, not proof of source authenticity. This command takes the recovery lock, validates the raw options, preserves the original bytes under `reports/options-repair-originals/`, and atomically replaces only that existing session. The preserved bytes are included in the normal private backup. An identical valid session needs no repair. Re-run offline sync, coverage inventory and research validation afterward. No online acquisition or automatic approval is included.
