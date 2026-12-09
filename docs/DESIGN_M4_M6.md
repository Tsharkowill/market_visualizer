# Milestone 4–6 Design Decisions (`MV-011`–`MV-019`)

Locked design specification for Milestones 4–6, resolved during the post-Milestone-3 design review. Agents implementing `MV-011`–`MV-019` must follow these decisions verbatim and must not invent alternative conventions.

---

## 1. Multi-Dataset Scope (`MV-001 §7.8`)

- **Scope for `MV-011`–`MV-019`:** Strictly daily **`yfinance-eq-ohlcv`**.
- **Extensibility:** Keep SQLite schemas, canonical asset models, analytics parameters (`annualization_factor`), and comparison/export envelopes dataset-aware so `coingecko-crypto-market-chart` (hourly USD) and real FRED `macro` series can be added post-`MV-019` without breaking changes.
- Do **not** add `coingecko/` or `macro/` adapters in `MV-011`–`MV-019`.

---

## 2. SQLite Persistence & Migrations (`MV-011`)

- **Library:** Python stdlib `sqlite3` (no SQLAlchemy/Alembic or heavy ORM layer).
- **Connection pragmas:** Enable `PRAGMA foreign_keys = ON;` and `PRAGMA journal_mode = WAL;` (with `busy_timeout = 5000`).
- **Database path:** Read from `settings.sqlite_db_path` (default `${APP_DATA_DIR}/market_visualizer.db`). Create parent directories if missing. Tests must always pass an isolated temporary SQLite path (`tmp_path / "test.db"`).
- **Migrations:** Numbered SQL migration files under `backend/src/market_visualizer/storage/migrations/` (e.g., `001_initial.sql`, `002_asset_registry.sql`, ...) tracked in a `schema_migrations(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)` table.
  - Migrations run idempotently on app startup and via an explicit helper `apply_migrations(conn)`.
  - Multi-statement writes (tag assignments, collection reordering, workspace saves) must execute inside explicit transactions.
- **Boundary:** Never store historical OHLCV rows or duplicated market-data series in SQLite.

---

## 3. Canonical Asset Identity & Catalog Sync (`MV-012`)

- **Canonical `asset_id`:** Keep deterministic namespaced IDs (**`yfinance:{TICKER}`**, e.g., `yfinance:AAPL`, `yfinance:AAUC.TO`) as `assets.id` in SQLite.
  - Preserves compatibility with `MV-008`–`MV-010` URLs and keeps IDs deterministic across DB rebuilds and test fixtures.
  - `TICKER` and `TICKER.TO` remain distinct canonical assets.
- **Tables:**
  - `assets`:
    - `id TEXT PRIMARY KEY` (e.g., `yfinance:AAPL`, `yfinance:AAUC.TO`)
    - `display_name TEXT NOT NULL` (initial default: `provider_symbol`)
    - `asset_type TEXT NOT NULL` (e.g., `'equity'`; extensible for `'crypto'`, `'macro_series'`)
    - `primary_exchange TEXT NULL` (e.g., `'TSX'`, or `NULL` when not unambiguously known)
    - `currency TEXT NULL` (e.g., `'CAD'`, `'USD'`, or `NULL` when not unambiguously known)
    - `country TEXT NULL` (e.g., `'CA'`, `'US'`, or `NULL`)
    - `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` (ISO 8601 UTC)
  - `asset_provider_mappings`:
    - `provider TEXT NOT NULL` (e.g., `'yfinance'`)
    - `provider_symbol TEXT NOT NULL` (verbatim directory name, e.g., `'AAUC.TO'`)
    - `dataset_id TEXT NOT NULL` (e.g., `'yfinance-eq-ohlcv'`)
    - `asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE`
    - `is_active INTEGER NOT NULL DEFAULT 1`
    - `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`
    - `PRIMARY KEY (provider, provider_symbol, dataset_id)` (or unique `(provider, provider_symbol)` mapped to canonical `asset_id`)
- **Catalog-to-SQLite sync:** Automatically upsert discovered lake assets into `assets` and `asset_provider_mappings` idempotently during startup and catalog refresh. Upserts must **never** clobber user-assigned tags, collections, or manual metadata fields.
- **Lookup:** Support lookup by canonical `asset_id` and by `(provider, provider_symbol)`. OHLCV queries resolve canonical `asset_id` → provider mapping → catalog snapshot.

---

## 4. Provider Classifications, Custom Tags & Collections (`MV-013`, `MV-014`)

Keep provider classifications strictly separate from user-defined custom tags.

- **Provider classifications (`provider_classifications` table):**
  - Columns: `asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE`, `scheme TEXT NOT NULL` (`'exchange' | 'country' | 'currency' | 'sector' | 'industry'`), `value TEXT NOT NULL`, `provider TEXT NOT NULL`, `provenance TEXT NOT NULL`, `updated_at TEXT NOT NULL`.
  - Unique key: `(asset_id, scheme, provider)`.
  - **Initial population (offline, deterministic):** Auto-populate exchange/country/currency from unambiguous Yahoo symbol suffixes during sync:
    - `.TO` → `exchange='TSX'`, `country='CA'`, `currency='CAD'`, `provenance='symbol_suffix_rule'`.
    - Other unambiguous suffixes if discovered (e.g., `.V` → `TSXV`/`CA`/`CAD`, `.L` → `LSE`/`GB`/`GBP`) only when explicitly mapped in a deterministic rule table.
    - Unsuffixed symbols → do not fabricate an exchange; mark `country='US'` / `currency='USD'` only with explicit `provenance='inferred_unsuffixed_yfinance'` (or leave `exchange` unset/`unknown`) so provenance is transparent.
  - **Deferred:** Sector and industry enrichment are deferred until an upstream lake metadata file or offline seed importer is added later. The schema supports `scheme IN ('sector', 'industry')` immediately.
- **Custom tags (`tags` + `asset_tags`):**
  - `tags(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, slug TEXT NOT NULL UNIQUE, description TEXT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
  - `asset_tags(asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE, tag_id TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE, created_at TEXT NOT NULL, PRIMARY KEY (asset_id, tag_id))`
  - True many-to-many; tag names trimmed and case-insensitively deduplicated via normalized `slug`.
- **Asset collections / watchlists (`collections` + `collection_items`):**
  - `collections(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
  - `collection_items(collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE, asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE, position INTEGER NOT NULL, added_at TEXT NOT NULL, PRIMARY KEY (collection_id, asset_id))`
  - Ordered by `position ASC`; supports create, read, update, delete, add/remove assets, and explicit reordering.
- **Market Explorer (`MV-014`):**
  - Paginated, bounded search/filter endpoint (`limit` default 50, max 200) supporting text query `q`, provider classification filters (`exchange`, `currency`, `country`, plus `sector`/`industry` pass-through), custom tag filters (`tag_ids` / `tag_slugs`), and `collection_id` filter.
  - UI lets users combine search + classification/tag filters and add selected assets into a saved collection.

---

## 5. Analytics Math Conventions (`MV-015`)

All `analytics/` functions must be pure Python (no FastAPI imports), importable directly from scripts/notebooks, and return typed objects with explicit units and parameters.

> **Workflow note:** Write the deterministic golden test suite for `MV-015` (and `MV-016`) first before implementation.

### Shared rules
- **Input:** Sequence of `(trading_date, close)` observations sorted ascending by `trading_date`. Reject unsorted/duplicate dates or invalid parameters (`window < 1`, or `window < 2` for volatility) with explicit domain `ValueError`s.
- **Units:** Decimal fractions (`0.05` = +5%, `-0.25` = -25%), except `rsi` which is `0.0`–`100.0` (`unit="index_0_100"`).
- **Warmup & missing values:** Strict full-window (`min_periods = window`). Emit `None` (serialized as JSON `null`) for warmup rows or undefined calculations (e.g., division by zero or non-positive price for log returns). **Never** emit `NaN` or `Inf`.

### Six `MV-015` single-series primitives
1. **`returns(series, method="simple")`** (`method: Literal["simple", "log"] = "simple"`):
   - Index `0` is always `None`.
   - `simple`: `(p[t] / p[t-1]) - 1.0` (returns `None` if `p[t-1] <= 0` or either value is `None`).
   - `log`: `math.log(p[t] / p[t-1])` (returns `None` if `p[t] <= 0` or `p[t-1] <= 0` or either value is `None`).
   - Unit: `"fraction"` (simple) / `"log_return"` (log).
2. **`sma(series, window)`** (rolling mean):
   - Requires `window >= 1`.
   - Indices `0 .. window - 2` are `None`; if any observation inside the window is `None`, emit `None`.
   - `sma[t] = sum(p[t - window + 1 : t + 1]) / window`.
   - Unit: `"price"`.
3. **`ema(series, window)`**:
   - Requires `window >= 1`. `alpha = 2.0 / (window + 1.0)`.
   - Seeded with the `window`-bar SMA at index `window - 1` (TradingView / TA-Lib convention).
   - Indices `0 .. window - 2` are `None`.
   - For `t >= window`: `ema[t] = alpha * p[t] + (1.0 - alpha) * ema[t-1]`.
   - Unit: `"price"`.
4. **`rsi(series, window=14)`** (Wilder's RSI):
   - Requires `window >= 1`.
   - Compute price changes `delta[t] = p[t] - p[t-1]` for `t >= 1`; `gain[t] = max(delta[t], 0.0)`, `loss[t] = max(-delta[t], 0.0)`.
   - Indices `0 .. window - 1` are `None`.
   - At index `window`: `avg_gain = sum(gain[1 : window + 1]) / window`, `avg_loss = sum(loss[1 : window + 1]) / window`.
   - For `t > window`: Wilder smoothing:
     - `avg_gain = (avg_gain * (window - 1) + gain[t]) / window`
     - `avg_loss = (avg_loss * (window - 1) + loss[t]) / window`
   - Edge cases:
     - If `avg_loss == 0.0` and `avg_gain == 0.0` → `rsi = 50.0`
     - If `avg_loss == 0.0` and `avg_gain > 0.0` → `rsi = 100.0`
     - Otherwise `rs = avg_gain / avg_loss`, `rsi = 100.0 - (100.0 / (1.0 + rs))`.
   - Unit: `"index_0_100"`.
5. **`rolling_volatility(series, window=20, annualization_factor=252)`**:
   - Requires `window >= 2`. `annualization_factor: int | None = 252` (`None` = unannualized daily std; positive int multiplies by `math.sqrt(annualization_factor)`).
   - Computed on **simple daily returns** `r[t]` (`r[0]` is `None`).
   - Uses **sample standard deviation (`ddof=1`)** over the `window` returns ending at `t`.
   - First valid value is at index `window` (since `r[1 .. window]` gives the first `window` returns); indices `0 .. window - 1` are `None`.
   - Unit: `"fraction_annualized"` when `annualization_factor` is set, else `"fraction_per_period"`.
6. **`drawdown(series)`**:
   - Based on `close` price (already split-and-dividend-adjusted in `yfinance-eq-ohlcv`).
   - Tracks `running_peak[t] = max(running_peak[t-1], p[t])`.
   - `drawdown[t] = (p[t] / running_peak[t]) - 1.0` — always `<= 0.0` (`0.0` at new peaks; e.g., `-0.25` for a 25% drawdown).
   - Also returns summary `max_drawdown` (`<= 0.0`), `peak_date`, and `trough_date`.
   - Unit: `"fraction"`.

---

## 6. Cross-Asset Comparison & Pairwise Correlations (`MV-016`)

- **Bounds:** Minimum 2 assets, maximum **10 assets** per comparison request; same row cap (`20000` aligned dates).
- **Calendar alignment (`alignment: Literal["inner", "outer_null"] = "inner"`):**
  - `"inner"` (default): Intersection of `trading_date` values present in **all** requested assets within `[start_date, end_date]`. Prevents synthetic 0%-return holiday bars across US vs. `.TO` (TSX) calendars.
  - `"outer_null"` (opt-in): Sorted union of `trading_date` values across all requested assets, emitting `None` (`null`) on dates where an asset did not trade.
  - **No forward-fill** in v1.
- **Normalization (`normalization: Literal["base_100", "cumulative_return", "raw"] = "base_100"`):**
  - Baseline date `t0` is the **first common non-null trading date** in the requested window.
  - `"base_100"`: `100.0 * (close[t] / close[t0])` (at `t0`, every asset is `100.0`).
  - `"cumulative_return"`: `(close[t] / close[t0]) - 1.0` (at `t0`, every asset is `0.0`).
  - `"raw"`: Unnormalized adjusted `close`.
  - If zero overlapping trading dates exist, return empty aligned series + warning (`NO_COMMON_DATES`) cleanly (never HTTP 500).
- **Pairwise return correlation:**
  - Computed via Pearson correlation on **aligned simple daily returns** (never raw prices).
  - Return a full-period `correlation_matrix` (symmetric, `1.0` on diagonal when variance > 0, `None` when fewer than 2 valid overlapping return pairs exist or either series has zero variance).
  - Support optional `rolling_correlation_window: int | None = None` (`>= 2`) for pairwise rolling correlation series on aligned simple returns.
- **Currency & overlap caveats:**
  - Never silently FX-convert.
  - Preserve per-series `currency`, `exchange`, `dataset_id`, `frequency`, `price_adjustment`, and `snapshot_date`.
  - Emit structured `warnings: list[ComparisonWarning]` (`code`, `message`, `details`) covering:
    - `MIXED_CURRENCIES` (e.g., `USD` + `CAD` in same comparison)
    - `UNKNOWN_CURRENCY` (one or more assets have `currency=None`)
    - `PARTIAL_DATE_OVERLAP` (common overlap starts later than requested `start_date` or ends earlier than `end_date`)
    - `DROPPED_NON_COMMON_DATES` (count of exchange-holiday / non-overlapping rows excluded under `"inner"` alignment)
    - `NO_COMMON_DATES` (empty intersection)

---

## 7. Versioned Workspace & Visualization Configuration (`MV-017`, `MV-018`)

### SQLite storage
Two tables (no duplicated market-data rows):
- `visualization_configs(id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, schema_version INTEGER NOT NULL, config_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
- `workspaces(id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NULL, schema_version INTEGER NOT NULL, layout_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`

### `schema_version: 1` Pydantic contracts (validated on save and on load)

**Visualization config (`kind` discriminated union):**
```json
{
  "schema_version": 1,
  "kind": "price_time_series",
  "dataset_id": "yfinance-eq-ohlcv",
  "asset_id": "yfinance:AAPL",
  "date_range": { "preset": "1Y", "start_date": null, "end_date": null },
  "overlays": [
    { "type": "sma", "window": 20 },
    { "type": "ema", "window": 50 }
  ]
}
```
```json
{
  "schema_version": 1,
  "kind": "asset_comparison",
  "dataset_id": "yfinance-eq-ohlcv",
  "asset_ids": ["yfinance:AAPL", "yfinance:MSFT"],
  "date_range": { "preset": "1Y", "start_date": null, "end_date": null },
  "alignment": "inner",
  "normalization": "base_100"
}
```
- `date_range` supports either a preset (`"1M" | "3M" | "6M" | "1Y" | "5Y" | "MAX"`) or explicit `start_date` / `end_date` (`YYYY-MM-DD`, validated `start_date <= end_date`).
- Unsupported `schema_version` or invalid JSON returns a clear structured validation error (`VALIDATION_ERROR` / `INVALID_CONFIG`).

**Workspace layout (`schema_version: 1`):**
```json
{
  "schema_version": 1,
  "type": "stack",
  "columns": 1,
  "panels": [
    {
      "panel_id": "pnl_1",
      "visualization_id": "viz_123",
      "order": 0,
      "span": 1
    }
  ]
}
```
- `columns` is `1` or `2`; `span` is `1` or `2` (`span <= columns`).
- Every `visualization_id` referenced in `panels` must exist in `visualization_configs`.

### `MV-018` UI scope
- Create, rename, open, delete, and manually save workspaces.
- Add/edit/remove/reorder panels in the 1-or-2-column stack.
- Render **`price_time_series`** panels with optional same-axis **SMA / EMA overlays** (computed by the backend `MV-015` primitives, rendered as additional lines on the `MV-009` D3 chart).
- Defer multi-line `asset_comparison` panel UI and separate-axis sub-panel indicators (RSI, drawdown, rolling volatility) to post-`MV-018` tickets.

---

## 8. Data Export & Python Interoperability (`MV-019`)

- **Formats:** CSV and Parquet for bounded OHLCV (+ optional `MV-015` indicator columns) and `MV-016` comparison results.
- **CSV rules:**
  - Plain **RFC 4180 CSV** — **no `#` comment header lines** (so `pandas.read_csv()`, Polars, DuckDB, and Excel load files directly without flags).
  - Include explicit tidy provenance columns (`asset_id`, `dataset_id`, `trading_date`, `currency`, `price_adjustment`, `snapshot_date`, plus data/indicator columns).
  - Attach safe HTTP response headers (`Content-Disposition`, `X-MV-Dataset-Id`, `X-MV-Row-Count`, `X-MV-Truncated`).
- **Parquet rules:**
  - Same tidy columns plus UTF-8 key-value Arrow schema metadata (`mv.dataset_id`, `mv.asset_id` / `mv.asset_ids`, `mv.frequency`, `mv.price_adjustment`, `mv.snapshot_date`, `mv.analytics_params`).
- **Bounds:** Enforce `max_rows = 20000` (single-asset) and `max_assets = 10` (comparison); reject unbounded full-lake exports with `VALIDATION_ERROR`.
- **Python documentation:** Provide runnable, verified Python examples (catalog lookup, OHLCV query, `MV-015` analytics, `MV-016` comparison) that import `market_visualizer` directly without running FastAPI.
