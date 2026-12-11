"""Application service for bounded CSV / Parquet data export (MV-019).

Implements ``docs/DESIGN_M4_M6.md §8``:

* CSV is plain RFC 4180 (CRLF line endings, no ``#`` comment lines) so that
  ``pandas.read_csv()``, Polars, DuckDB and Excel load it without flags.
* Parquet carries the same tidy columns plus UTF-8 ``mv.*`` key-value
  metadata in the Arrow schema.
* Exports are bounded: ``MAX_EXPORT_ROWS`` rows per asset and
  ``MAX_EXPORT_ASSETS`` assets per comparison.

No FastAPI or HTTP objects — importable from any Python client.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from market_visualizer.analytics.indicators import (
    drawdown,
    ema,
    returns,
    rolling_volatility,
    rsi,
    sma,
)
from market_visualizer.analytics.models import PriceObservation
from market_visualizer.application.comparison_service import compare_assets_service
from market_visualizer.application.ohlcv_service import get_ohlcv

MAX_EXPORT_ROWS = 20_000
MAX_EXPORT_ASSETS = 10
MIN_COMPARISON_ASSETS = 2
MAX_INDICATORS = 10

FORMAT_CSV = "csv"
FORMAT_PARQUET = "parquet"
SUPPORTED_FORMATS = (FORMAT_CSV, FORMAT_PARQUET)

_CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
_PARQUET_MEDIA_TYPE = "application/vnd.apache.parquet"

_PROVENANCE_COLUMNS = [
    "asset_id",
    "dataset_id",
    "trading_date",
    "currency",
    "price_adjustment",
    "snapshot_date",
    "frequency",
]
_OHLCV_COLUMNS = ["open", "high", "low", "close", "volume", "dividends", "stock_splits"]


class ExportValidationError(ValueError):
    """Raised when an export request violates a bound or is malformed.

    Maps to the ``VALIDATION_ERROR`` API code.
    """

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.details = details


@dataclass(frozen=True, slots=True)
class ExportResult:
    """A rendered export payload plus safe response metadata."""

    content: bytes
    media_type: str
    filename: str
    dataset_id: str
    row_count: int
    truncated: bool
    format: str
    extra: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _validate_format(fmt: str) -> str:
    fmt = (fmt or "").lower()
    if fmt not in SUPPORTED_FORMATS:
        raise ExportValidationError(
            f"Unsupported export format {fmt!r}. Use 'csv' or 'parquet'.",
            {"supported": list(SUPPORTED_FORMATS)},
        )
    return fmt


def _validate_max_rows(max_rows: int | None) -> int:
    if max_rows is None:
        return MAX_EXPORT_ROWS
    if max_rows < 1 or max_rows > MAX_EXPORT_ROWS:
        raise ExportValidationError(
            f"max_rows must be between 1 and {MAX_EXPORT_ROWS}.",
            {"max_rows": max_rows, "limit": MAX_EXPORT_ROWS},
        )
    return max_rows


def _safe_filename_part(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_") or "export"


def parse_indicator_specs(spec: str | None) -> list[tuple[str, int | None]]:
    """Parse a comma-separated indicator spec, e.g. ``"sma:20,rsi:14,drawdown"``.

    Supported: ``sma:N``, ``ema:N``, ``rsi:N``, ``volatility:N``,
    ``returns``, ``drawdown``.
    """
    if not spec or not spec.strip():
        return []
    parsed: list[tuple[str, int | None]] = []
    seen: set[tuple[str, int | None]] = set()
    for raw in spec.split(","):
        token = raw.strip().lower()
        if not token:
            continue
        name, _, window_str = token.partition(":")
        if name in ("returns", "drawdown"):
            if window_str:
                raise ExportValidationError(f"Indicator {name!r} does not take a window.")
            entry = (name, None)
            if entry not in seen:
                seen.add(entry)
                parsed.append(entry)
            continue
        if name not in ("sma", "ema", "rsi", "volatility"):
            raise ExportValidationError(
                f"Unsupported indicator {name!r}.",
                {"supported": ["sma:N", "ema:N", "rsi:N", "volatility:N", "returns", "drawdown"]},
            )
        try:
            window = int(window_str)
        except ValueError:
            raise ExportValidationError(
                f"Indicator {name!r} requires an integer window, e.g. '{name}:20'."
            ) from None
        if window < 1 or window > 1000:
            raise ExportValidationError(f"Indicator window must be in 1..1000, got {window}.")
        if name == "volatility" and window < 2:
            raise ExportValidationError("volatility window must be >= 2.")
        entry = (name, window)
        if entry not in seen:
            seen.add(entry)
            parsed.append(entry)
    if len(parsed) > MAX_INDICATORS:
        raise ExportValidationError(f"At most {MAX_INDICATORS} indicators may be exported.")
    return parsed


def compute_indicator_columns(
    bars: list[dict], specs: list[tuple[str, int | None]]
) -> dict[str, list[float | None]]:
    """Compute indicator columns aligned to *bars* using the MV-015 primitives."""
    obs = [PriceObservation(trading_date=b["trading_date"], close=b["close"]) for b in bars]
    columns: dict[str, list[float | None]] = {}
    for name, window in specs:
        if not obs:
            columns[_indicator_column(name, window)] = []
            continue
        if name == "sma":
            values = sma(obs, window=window or 1).values
        elif name == "ema":
            values = ema(obs, window=window or 1).values
        elif name == "rsi":
            values = rsi(obs, window=window or 14).values
        elif name == "volatility":
            values = rolling_volatility(obs, window=window or 20).values
        elif name == "returns":
            values = returns(obs).values
        else:
            values = drawdown(obs).values
        columns[_indicator_column(name, window)] = list(values)
    return columns


def _indicator_column(name: str, window: int | None) -> str:
    return name if window is None else f"{name}_{window}"


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------


def _render_csv(columns: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")  # RFC 4180 default dialect
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return buf.getvalue().encode("utf-8")


def _render_parquet(columns: list[str], rows: list[list[Any]], metadata: dict[str, str]) -> bytes:
    data = {name: [row[i] for row in rows] for i, name in enumerate(columns)}
    table = pa.table(data)
    existing = table.schema.metadata or {}
    merged = dict(existing)
    merged.update({k.encode("utf-8"): v.encode("utf-8") for k, v in metadata.items()})
    table = table.replace_schema_metadata(merged)
    sink = io.BytesIO()
    pq.write_table(table, sink)
    return sink.getvalue()


def _render(
    fmt: str, columns: list[str], rows: list[list[Any]], metadata: dict[str, str]
) -> tuple[bytes, str]:
    if fmt == FORMAT_CSV:
        return _render_csv(columns, rows), _CSV_MEDIA_TYPE
    return _render_parquet(columns, rows, metadata), _PARQUET_MEDIA_TYPE


# ---------------------------------------------------------------------------
# Single-asset OHLCV export
# ---------------------------------------------------------------------------


def export_ohlcv(
    asset_id: str,
    fmt: str = FORMAT_CSV,
    dataset_id: str = "yfinance-eq-ohlcv",
    start_date: str | None = None,
    end_date: str | None = None,
    max_rows: int | None = None,
    indicators: str | None = None,
) -> ExportResult:
    """Export bounded OHLCV (plus optional MV-015 indicator columns) for one asset.

    Raises:
        ExportValidationError: On unsupported format, bad bound, or bad indicator spec.
        DataAccessError: Propagated from the data-access layer (unknown asset, etc.).
    """
    fmt = _validate_format(fmt)
    row_limit = _validate_max_rows(max_rows)
    specs = parse_indicator_specs(indicators)

    data = get_ohlcv(
        asset_id=asset_id,
        dataset_id=dataset_id,
        start_date=start_date,
        end_date=end_date,
        max_rows=row_limit,
    )
    bars = data["bars"]
    indicator_cols = compute_indicator_columns(bars, specs)
    snapshot_date = data["coverage"].get("snapshot_date") or ""
    truncated = bool(data["coverage"].get("truncated"))

    columns = _PROVENANCE_COLUMNS + _OHLCV_COLUMNS + list(indicator_cols)
    rows: list[list[Any]] = []
    for i, bar in enumerate(bars):
        rows.append(
            [
                data["asset_id"],
                data["dataset_id"],
                bar["trading_date"],
                data["currency"],
                data["price_adjustment"],
                snapshot_date,
                data["frequency"],
            ]
            + [bar.get(c) for c in _OHLCV_COLUMNS]
            + [vals[i] for vals in indicator_cols.values()]
        )

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "max_rows": row_limit,
        "indicators": list(indicator_cols),
    }
    metadata = {
        "mv.dataset_id": data["dataset_id"],
        "mv.asset_id": data["asset_id"],
        "mv.frequency": data["frequency"] or "",
        "mv.price_adjustment": data["price_adjustment"] or "",
        "mv.snapshot_date": snapshot_date,
        "mv.analytics_params": json.dumps(params, sort_keys=True),
    }
    content, media_type = _render(fmt, columns, rows, metadata)
    filename = f"{_safe_filename_part(data['asset_id'])}_ohlcv.{fmt}"
    return ExportResult(
        content=content,
        media_type=media_type,
        filename=filename,
        dataset_id=data["dataset_id"],
        row_count=len(rows),
        truncated=truncated,
        format=fmt,
    )


# ---------------------------------------------------------------------------
# Comparison export
# ---------------------------------------------------------------------------


def export_comparison(
    asset_ids: list[str],
    fmt: str = FORMAT_CSV,
    dataset_id: str = "yfinance-eq-ohlcv",
    start_date: str | None = None,
    end_date: str | None = None,
    alignment: str = "inner",
    normalization: str = "base_100",
    max_rows: int | None = None,
) -> ExportResult:
    """Export a bounded MV-016 comparison as a tidy long table.

    One row per (asset, aligned trading date) with the normalized ``value``.

    Raises:
        ExportValidationError: On unsupported format, bad bound, or asset count.
        ValueError: On invalid alignment / normalization (from the engine).
    """
    fmt = _validate_format(fmt)
    row_limit = _validate_max_rows(max_rows)
    if not asset_ids:
        raise ExportValidationError("asset_ids is required; full-lake exports are not allowed.")
    unique_ids = list(dict.fromkeys(asset_ids))
    if len(unique_ids) < MIN_COMPARISON_ASSETS or len(unique_ids) > MAX_EXPORT_ASSETS:
        raise ExportValidationError(
            f"Comparison export requires {MIN_COMPARISON_ASSETS}-{MAX_EXPORT_ASSETS} "
            "distinct assets.",
            {"asset_count": len(unique_ids), "max_assets": MAX_EXPORT_ASSETS},
        )
    if alignment not in ("inner", "outer_null"):
        raise ExportValidationError("alignment must be 'inner' or 'outer_null'.")
    if normalization not in ("base_100", "cumulative_return", "raw"):
        raise ExportValidationError(
            "normalization must be 'base_100', 'cumulative_return', or 'raw'."
        )

    series_inputs: list[dict] = []
    meta_by_asset: dict[str, dict] = {}
    any_truncated = False
    snapshot_dates: dict[str, str] = {}
    for aid in unique_ids:
        data = get_ohlcv(
            asset_id=aid,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
            max_rows=row_limit,
        )
        any_truncated = any_truncated or bool(data["coverage"].get("truncated"))
        snap = data["coverage"].get("snapshot_date") or ""
        snapshot_dates[data["asset_id"]] = snap
        meta = {
            "currency": data["currency"],
            "exchange": data.get("primary_exchange") or "",
            "snapshot_date": snap,
            "dataset_id": data["dataset_id"],
            "frequency": data["frequency"],
            "price_adjustment": data["price_adjustment"],
        }
        meta_by_asset[data["asset_id"]] = meta
        series_inputs.append(
            {
                "asset_id": data["asset_id"],
                "series": [
                    {"trading_date": b["trading_date"], "close": b["close"]} for b in data["bars"]
                ],
                "metadata": meta,
            }
        )

    result = compare_assets_service(
        series=series_inputs,
        alignment=alignment,
        normalization=normalization,
        start_date=start_date,
        end_date=end_date,
    )

    columns = _PROVENANCE_COLUMNS + ["alignment", "normalization", "value"]
    rows: list[list[Any]] = []
    for s in result["series_data"]:
        meta = meta_by_asset[s["asset_id"]]
        for d, v in zip(s["trading_dates"], s["values"], strict=True):
            rows.append(
                [
                    s["asset_id"],
                    meta["dataset_id"],
                    d,
                    meta["currency"],
                    meta["price_adjustment"],
                    meta["snapshot_date"],
                    meta["frequency"],
                    alignment,
                    normalization,
                    v,
                ]
            )

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "max_rows_per_asset": row_limit,
        "alignment": alignment,
        "normalization": normalization,
        "warnings": [w["code"] for w in result.get("warnings", [])],
    }
    metadata = {
        "mv.dataset_id": dataset_id,
        "mv.asset_ids": json.dumps(list(meta_by_asset)),
        "mv.frequency": next(iter(meta_by_asset.values()))["frequency"] or "",
        "mv.price_adjustment": next(iter(meta_by_asset.values()))["price_adjustment"] or "",
        "mv.snapshot_date": json.dumps(snapshot_dates, sort_keys=True),
        "mv.analytics_params": json.dumps(params, sort_keys=True),
    }
    content, media_type = _render(fmt, columns, rows, metadata)
    return ExportResult(
        content=content,
        media_type=media_type,
        filename=f"comparison_{len(unique_ids)}_assets.{fmt}",
        dataset_id=dataset_id,
        row_count=len(rows),
        truncated=any_truncated,
        format=fmt,
    )
