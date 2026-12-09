"""Explicit dataset registrations.

Each known dataset is instantiated as a ``DatasetDefinition`` from the
catalog models.  This file is the single source of truth for dataset
metadata — discovery (MV-006) reads against these definitions.

Only datasets explicitly defined here are active.  Future dataset types
are not added until needed.
"""

from market_visualizer.catalog.models import (
    DEFAULT_OHLCV_FIELD_MAPPING,
    DEFAULT_OHLCV_FIELD_SCHEMA,
    DatasetDefinition,
    DatasetType,
    Frequency,
    PriceAdjustment,
)

# ---------------------------------------------------------------------------
# yfinance equity OHLCV — the first and only registered dataset (Milestone 2)
# ---------------------------------------------------------------------------

YFINANCE_EQ_OHLCV: DatasetDefinition = DatasetDefinition(
    id="yfinance-eq-ohlcv",
    name="Yahoo Finance Equity OHLCV",
    description=(
        "Daily open/high/low/close/volume data for equity symbols from "
        "Yahoo Finance. Prices are split- and dividend-adjusted. The Date "
        "column is the exchange-local trading date (a plain ``DATE`` in the "
        "current lake; older snapshots stored a tz-aware ``TIMESTAMPTZ`` at "
        "``00:00`` exchange-local time and are converted accordingly)."
    ),
    dataset_type=DatasetType.OHLCV,
    frequency=Frequency.DAILY,
    price_adjustment=PriceAdjustment.SPLIT_AND_DIVIDEND_ADJUSTED,
    entity_type="equity",
    fields=DEFAULT_OHLCV_FIELD_SCHEMA,
    ohlcv_fields=DEFAULT_OHLCV_FIELD_MAPPING,
    date_semantics={
        "timezone": "America/New_York",
        "trading_date_format": "YYYY-MM-DD",
    },
    relative_root="yfinance/{TICKER}",
    provenance="yfinance",
    currency="USD",
    status="active",
)

# ---------------------------------------------------------------------------
# Registry lookup
# ---------------------------------------------------------------------------

_registered: dict[str, DatasetDefinition] = {
    YFINANCE_EQ_OHLCV.id: YFINANCE_EQ_OHLCV,
}


def registered_datasets() -> list[DatasetDefinition]:
    """Return all registered dataset definitions (not a dict, for API serialization)."""
    return list(_registered.values())


def get_dataset_definition(dataset_id: str) -> DatasetDefinition:
    """Return the ``DatasetDefinition`` for *dataset_id*, or ``None``."""
    return _registered.get(dataset_id)
