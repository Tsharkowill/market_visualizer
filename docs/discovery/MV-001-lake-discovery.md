# MV-001 — Market Data Lake Discovery Report

> **Layout update (2026-12-08, found during MV-010):** The lake was reorganized after this discovery.
> All 3,197 `yfinance/{TICKER}/` directories now hold a single `ohlcv.parquet` (no `ohlcv/{YYYY-MM-DD}/` snapshot folders, no empty placeholders), and `Date` is a plain `DATE` (the exchange-local trading date) rather than a tz-aware `TIMESTAMPTZ`. Columns are unchanged. The backend reads this layout; `snapshot_date` is now the file's modification date. The legacy snapshot layout and tz-aware conversion are still handled for older data. Sections below describing snapshot folders and `AT TIME ZONE` reflect the *original* discovery.

**Date:** 2026-12-05
**Status:** Complete — review corrections & decisions recorded

---

## 1. Lake Overview

| Property | Value |
|---|---|
| Root path | `~/market_data` |
| Total size | ~600 MB (6397 Parquet files) |
| Dataset domains | yfinance (equities), coingecko (crypto), macro (FRED) |
| No config/README files | Lake has no accompanying documentation or schema manifests |

**Sub-structure:**

```
~/market_data/
├── yfinance/          598 MB   — Equity OHLCV (6,395 ticker directories)
├── coingecko/          2.6 MB   — Crypto price/market_cap/volume (85 coins)
└── macro/             36 KB    — FRED macroeconomic series (6 parquet files)
```

---

## 2. Domain 1: Equity OHLCV (yfinance) — PRIMARY CANDIDATE

### 2.1 Physical layout

```
~/market_data/yfinance/{TICKER}/ohlcv/{YYYY-MM-DD}/ohlcv_{TICKER}_{YYYY-MM-DD}.parquet
```

- One directory per ticker symbol at depth 2.
- One Parquet file per date inside `ohlcv/`.
- Date directory names are YYYY-MM-DD.

### 2.2 Schema (verified across 3,195 tickers)

| Column | DuckDB Type | Notes |
|---|---|---|
| `Open` | DOUBLE | Split-adjusted |
| `High` | DOUBLE | Split-adjusted |
| `Low` | DOUBLE | Split-adjusted |
| `Close` | DOUBLE | Split-adjusted |
| `Volume` | BIGINT | Share count, integer |
| `Dividends` | DOUBLE | Usually 0.0 |
| `Stock Splits` | DOUBLE | Usually 0.0 |
| `Date` | TIMESTAMP WITH TIME ZONE | Timezone = `Canada/Pacific` |

**All 3,195 tickers with data share this identical schema.**

### 2.3 Representative example: MSFT

| Property | Value |
|---|---|
| Ticker directory | `yfinance/MSFT/ohlcv/` |
| Date directories present | 3 (`2026-11-19`, `2026-11-24`, `2026-11-25`) |
| Combined rows across all 3 files | 30,762 *(3 full-history snapshots — NOT disjoint chunks)* |
| Historical range (exchange date) | 1986-03-13 to 2026-11-23 (~40.7 years, daily bars) |
| Rows per file | 10,252 – 10,256 (~252 trading days/year; +2 rows per newer snapshot) |

**Verification query:**

```sql
SELECT MIN("Date"), MAX("Date"), COUNT(*)
FROM read_parquet('/home/sharko/market_data/yfinance/MSFT/ohlcv/2026-11-24/ohlcv_MSFT_2026-11-24.parquet');
```

Result: `1986-03-12 21:00:00-08:00` → `2026-11-22 22:00:00-07:00`, 10,254 rows.

> **Timezone shift note:** `1986-03-12 21:00:00-08:00` is `1986-03-13 00:00:00-05:00` (`America/New_York`, MSFT's actual IPO date), and `2026-11-22 22:00:00-07:00` is `2026-11-23 00:00:00-05:00` (Monday). Casting `"Date"::DATE` in Pacific/Mountain time shifts every daily trading bar 1 day early (including onto Sundays).

### 2.4 Representative example: AAPL

| Property | Value |
|---|---|
| Ticker directory | `yfinance/AAPL/ohlcv/` |
| Date directories present | 5 (`2026-11-19`, `2026-11-22`, `2026-11-24`, `2026-11-25`, `2026-11-26`) |
| Only file with data | `2026-11-24` (11,580 rows) |
| Historical range | 1980-12-11 to 2026-11-24 |

### 2.5 Ticker population summary

| Metric | Value |
|---|---|
| Ticker directories | 6,395 |
| Tickers with non-zero rows | 3,197 |
| Tickers with exactly 1 date file | 3,194 |
| Tickers with multi-file coverage | 3 (AAPL=5, MSFT=3, 1 unnamed) |

**The top tickers by row count:** MSFT (30,762), AA (16,334), GT (16,334), XRX (16,334), DIS (16,333), JNJ (16,333). Most populated tickers have ~16,333 rows (~64 years of daily data in a single file).

---

## 3. Domain 2: Crypto (coingecko)

### 3.1 Physical layout

```
~/market_data/coingecko/{COIN}/ohlcv/{YYYY-MM-DD}/ohlcv_{COIN}_{YYYY-MM-DD}.parquet
```

### 3.2 Schema (4 columns, NO OHLCV)

| Column | DuckDB Type | Notes |
|---|---|---|
| `price` | DOUBLE | USD |
| `market_cap` | DOUBLE | USD |
| `volume` | DOUBLE | 24h volume, USD |
| `timestamp` | TIMESTAMP | No timezone info |

**This is NOT OHLCV data.** It is a single-price snapshot (appears to be hourly, with 720 rows per date file covering 30 days at 1-hour intervals). No Open/High/Low columns exist.

### 3.3 Example: Bitcoin

- 3 date files, 1,607 total rows across them
- Time range: 2026-10-25 to 2026-11-26
- Hourly granularity (timestamps at 1-hour intervals)

---

## 4. Domain 3: Macro (FRED)

### 4.1 Physical layout

```
~/market_data/macro/rates/date={YYYY-MM-DD}/{SERIES_NAME}.parquet
```

### 4.2 Schemas

**Simple series (TEST_SERIES, TIMED_SERIES, VAL_SERIES):**
| Column | Type |
|---|---|
| `date` | DATE |
| `value` | DOUBLE |

**Metadata-rich series (SERIES_A, SERIES_B, S1):**
| Column | Type | Notes |
|---|---|---|
| `date` | DATE | |
| `value` | DOUBLE | |
| `series_name` | VARCHAR | |
| `unit` | VARCHAR | e.g. "unitless" |
| `frequency` | VARCHAR | e.g. "unknown" |
| `source` | VARCHAR | "FRED" |
| `timestamp` | TIMESTAMP WITH TIME ZONE | File ingest timestamp |

### 4.3 Coverage

Only **one date directory** exists: `date=2023-01-01`. Each file has 1 row. This dataset is essentially a placeholder and not useful for the first vertical slice.

---

## 5. Verified Integration Assumptions

### 5.1 Lake path configuration

- The lake root is `~/market_data` on the host machine.
- Docker runtime should receive the lake as a **bind mount** or **volume** at a configurable path (e.g., `/data/market_data`).
- The path should be passed via environment variable or config file — **not hardcoded** (per ARCHITECTURE.md §6).

### 5.2 Read-only access

- All Parquet files are read-only by the application.
- DuckDB `read_parquet()` is sufficient for querying; no table registration or write operations needed.

### 5.3 Equities → first vertical slice

The **yfinance equity OHLCV** is the verified primary dataset for MV-005–MV-008:

- **Dataset ID suggestion:** `yfinance-eq-ohlcv`
- **Frequency:** Daily (`1d`)
- **Query path:** Latest valid non-empty snapshot under `yfinance/{TICKER}/ohlcv/{INGEST_DATE}/ohlcv_{TICKER}_{INGEST_DATE}.parquet`
- **Ticker → asset mapping:** The directory name is the raw Yahoo Finance `provider_symbol`. Exchange-suffixed symbols (e.g., `AAUC.TO` on TSX in CAD vs. `AAUC` on US exchanges in USD) are **separate canonical assets** — never merged — because they have distinct currencies, exchanges, and trading calendars.

### 5.4 Date alignment & timezone semantics for equities

- Data is **daily** OHLCV (~252 rows/year; e.g., MSFT's `2026-11-24` file contains 10,254 daily bars from 1986 to 2026, not intraday data).
- The `YYYY-MM-DD` directory in the file path is the **ingestion/snapshot date**, NOT the trading date of the rows inside.
- Each non-empty file is a **full historical snapshot** up to that ingestion date. Do **not** glob and union multiple snapshot files for a ticker (doing so duplicates every historical bar and can mix different split/dividend adjustment bases).
- The `Date` column stores `America/New_York` midnight timestamps localized/displayed in `Canada/Pacific` (or host local time), which falls at `21:00`/`22:00` on the **previous calendar day**. Always derive the trading date via `("Date" AT TIME ZONE 'America/New_York')::DATE` rather than `"Date"::DATE`.

### 5.5 Handling empty/placeholder files and snapshot resolution

- Many date directories contain empty placeholder Parquet files (`__index_level_0__ BIGINT`, 0 rows), caused by rate-limited `yfinance` fetches or delisted/invalid symbols returning empty DataFrames that were written to disk anyway.
- During catalog discovery (`MV-006`), iterate date directories in **descending** `YYYY-MM-DD` order per ticker and inspect Parquet footers only (e.g., `pyarrow.parquet.ParquetFile.metadata` or DuckDB `parquet_metadata()`/`parquet_schema()` — no row scans).
- Select the **first (latest) file** with `num_rows > 0` and all required OHLCV columns (`Open`, `High`, `Low`, `Close`, `Volume`, `Date`). Record skipped empty/invalid files and tickers with zero valid snapshots in discovery diagnostics.

---

## 6. Commands Used to Verify

### Lake structure enumeration
```bash
find ~/market_data -maxdepth 1 -type f -o -type d | head -80
find ~/market_data/yfinance -type f -name "*.parquet" | sort | head -50
find ~/market_data/coingecko -type f | sort | head -50
find ~/market_data/macro -type f | sort | head -50
du -sh ~/market_data ~/market_data/yfinance ~/market_data/coingecko ~/market_data/macro
```

### Equity schema verification
```python
import duckdb
conn = duckdb.connect()

# Describe schema
conn.execute("DESCRIBE SELECT * FROM read_parquet('/home/sharko/market_data/yfinance/AAPL/ohlcv/2026-11-24/ohlcv_AAPL_2026-11-24.parquet')")

# Sample rows
conn.execute("SELECT * FROM read_parquet('/home/sharko/market_data/yfinance/AAPL/ohlcv/2026-11-24/ohlcv_AAPL_2026-11-24.parquet') LIMIT 5")

# Date range
conn.execute('SELECT MIN("Date"), MAX("Date") FROM read_parquet(\'/home/sharko/market_data/yfinance/MSFT/ohlcv/2026-11-24/ohlcv_MSFT_2026-11-24.parquet\')')

# Row count
conn.execute("SELECT COUNT(*) FROM read_parquet('/home/sharko/market_data/yfinance/MSFT/ohlcv/2026-11-24/ohlcv_MSFT_2026-11-24.parquet')")
```

### Schema consistency across all tickers
```python
# Iterate all ticker/date combos, record distinct schemas
# Verified: 3,195 tickers share exactly one OHLCV schema
```

### Ticker population scan
```python
# Count tickers with non-zero rows, date coverage distribution
# Found 3,197 tickers with data, 3,194 with exactly 1 date file
```

---

## 7. Resolved Decisions & Remaining Assumptions

### 7.1 Resolved — File-path date vs. data date

**Finding:** The `YYYY-MM-DD` in `~/market_data/yfinance/AAPL/ohlcv/2026-11-24/` is the ingestion/snapshot date, not the trading date.

**Decision:** Use the path date **only** to rank snapshots (latest valid non-empty snapshot wins) and report freshness metadata. Use `("Date" AT TIME ZONE 'America/New_York')::DATE` for all trading-date filtering and output.

### 7.2 Resolved — Multi-file per ticker pattern

**Finding:** `MSFT` has 3 valid Parquet files (~10,252–10,256 rows each, spanning 1986 → ingestion date); `AAPL` has 1 valid file + 4 empty placeholders. Multiple directories represent repeated full-history ingestion attempts on different dates (some failing/rate-limited and writing 0-row placeholders).

**Decision:** **Never** glob `**/*.parquet` across ingestion dates (which would duplicate every row for `MSFT` and mix split/dividend adjustment bases). Resolve each ticker to its **latest valid non-empty snapshot** during discovery/data access.

### 7.3 Resolved — Price normalization

**Finding:** `Open/High/Low/Close` are split-and-dividend-adjusted prices from yfinance (e.g., AAPL starts at ~$0.09 in 1980).

**Decision:** Serve adjusted prices as-is without re-adjustment, and document `price_adjustment: "split_and_dividend_adjusted"` in dataset catalog/API metadata.

### 7.4 Resolved — Ticker identity & `.TO` exchange suffixes

**Finding:** Directory names are Yahoo Finance symbols; some include exchange suffixes such as `.TO` (Toronto Stock Exchange).

**Decision:** Treat `TICKER` and `TICKER.TO` as **separate canonical assets** (different exchanges, trading calendars, and currencies: USD vs. CAD), consistent with `DATA_MODEL.md §2`.
- Preserve the exact directory name as `provider_symbol` under provider `yfinance`.
- Derive exchange/currency metadata only where unambiguous (e.g., `.TO` → `TSX` / `CAD`; unsuffixed symbols → `unknown` or inferred US/USD with explicit provenance until enriched).
- For Milestone 2 (`MV-005`–`MV-008`, before SQLite/MV-012), use a deterministic namespaced identifier (e.g., `yfinance:AAUC.TO`) rather than exposing filesystem paths, and map it into the SQLite canonical asset registry in `MV-012`.

### 7.5 Resolved — Coingecko hourly granularity

**Finding:** Crypto files contain hourly `price`, `market_cap`, `volume`, `timestamp` (likely from CoinGecko `/coins/{id}/market_chart`), not OHLCV candles.

**Decision:** Exclude from the first vertical slice. When added later, register as a separate dataset type (e.g., `coingecko-crypto-market-chart`) with explicit UTC timestamps and its own adapter rather than forcing it into the equity OHLCV schema.

### 7.6 Resolved — Macro data sufficiency

**Finding:** `macro/rates/date=2023-01-01/` contains 6 1-row files named `TEST_SERIES`, `TIMED_SERIES`, `VAL_SERIES`, `SERIES_A`, `SERIES_B`, `S1` — test/fixture artifacts rather than real FRED data.

**Decision:** Exclude from MVP; optionally surface as `not_configured` / `insufficient_data` in catalog diagnostics once macro catalog support is added.

### 7.7 Resolved — Timezone handling

**Finding:** Equity `Date` values are stored as `TIMESTAMPTZ` corresponding to `00:00:00 America/New_York`, which renders as `21:00`/`22:00` the previous day in Pacific/Mountain time.

**Decision:**
- For **daily equity OHLCV**, convert to exchange-local date (`("Date" AT TIME ZONE 'America/New_York')::DATE`) and return ISO `YYYY-MM-DD` `trading_date` in API responses (with dataset metadata declaring `frequency: "1d"` and exchange timezone conventions) so browser local timezones never shift daily candles onto wrong days/weekends.
- For **future intraday/hourly datasets** (e.g., CoinGecko), return explicit UTC ISO 8601 (`Z`) timestamps and let the frontend format for display.
- *Verification check for `MV-007`:* Spot-check both US and `.TO` tickers to confirm `("Date" AT TIME ZONE 'America/New_York')::DATE` yields zero weekend dates and matches expected trading calendars.

### 7.8 Out-of-scope upstream ingestion improvements (external to `market_visualizer`)

`market_visualizer` accesses `~/market_data` read-only and must not modify the lake. Separately, in the ingestion pipeline, the following improvements will prevent recurring lake issues:
1. **Guard writes:** Never write a Parquet file when `df.empty` or required OHLCV columns are missing; write atomically via `.tmp` + `os.replace()`.
2. **Rate-limit resilience:** Batch `yfinance` calls (25–50 tickers) with jittered sleep, exponential backoff on 429s/empty bursts, and a checkpoint log (`succeeded`, `rate_limited`, `no_data`) so retries only re-fetch failed symbols.
3. **Cleaner layout:** Prefer one canonical `yfinance/{TICKER}/ohlcv.parquet` per ticker (atomically replaced) or prune superseded snapshots so stale duplicates don't accumulate.
4. **Exchange-local `DATE`:** Store daily equity bars with a timezone-naive `DATE` column derived in exchange time (`America/New_York`).
5. **Crypto & macro hygiene:** Rename CoinGecko `ohlcv` to `market_chart` with UTC timestamps; isolate macro pipeline tests into temp directories instead of writing `TEST_SERIES` into `~/market_data`.

---

## 8. Recommendations for MV-005 through MV-008

1. **Use `yfinance-eq-ohlcv` as the first catalog dataset** (`frequency: "1d"`, `price_adjustment: "split_and_dividend_adjusted"`).
2. **Snapshot resolution (`MV-006`):** For each ticker, scan `ohlcv/{YYYY-MM-DD}/` newest-first using Parquet footer metadata only (`num_rows > 0` + required OHLCV columns) and select the single latest valid snapshot. Report skipped placeholders and empty tickers in diagnostics.
3. **Safe DuckDB query pattern (`MV-007`):** Query only the single resolved Parquet file (never `**/*.parquet`) and derive the trading date in Eastern time:
   ```sql
   SELECT
     ("Date" AT TIME ZONE 'America/New_York')::DATE AS trading_date,
     "Open" AS open,
     "High" AS high,
     "Low" AS low,
     "Close" AS close,
     "Volume" AS volume,
     "Dividends" AS dividends,
     "Stock Splits" AS stock_splits
   FROM read_parquet($parquet_path)
   WHERE ("Date" AT TIME ZONE 'America/New_York')::DATE BETWEEN $start_date AND $end_date
   ORDER BY trading_date ASC
   ```
4. **Separate asset identity for exchange suffixes:** Keep `TICKER` and `TICKER.TO` distinct (`provider_symbol` preserved verbatim); never merge across suffixes.
5. **Crypto & macro stay out of the first vertical slice:** Register them later under their own dataset types once ingested cleanly.
6. **Verify `AT TIME ZONE` against real US + `.TO` samples** during `MV-007` manual verification to confirm zero weekend-date shifts.

---

*Report generated from inspection of `~/market_data` using DuckDB for parquet schema introspection and Python for file-system enumeration.*
