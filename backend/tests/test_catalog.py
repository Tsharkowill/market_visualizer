"""Tests for the dataset catalog — models, registry, and validation.

No market-data lake is required. All tests use in-memory Pydantic validation
or small temporary files.
"""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from market_visualizer.catalog.models import (
    DEFAULT_OHLCV_FIELD_SCHEMA,
    DatasetDefinition,
    DatasetStatus,
    FieldSchema,
    Frequency,
    OHLCVFieldSchema,
    PriceAdjustment,
)
from market_visualizer.catalog.registry import (
    YFINANCE_EQ_OHLCV,
    get_dataset_definition,
    registered_datasets,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_parquet(path: Path, data: dict, num_rows: int = 1) -> None:
    """Write a tiny Parquet file with *data* repeated *num_rows* times."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.table(data)
    # Repeat rows
    if num_rows > 1:
        tables = [table] * num_rows
        table = pa.concat_tables(tables)
    pq.write_table(table, str(path))


# ---------------------------------------------------------------------------
# Tests — yfinance-eq-ohlcv registered definition matches MV-001
# ---------------------------------------------------------------------------


def test_yfinance_eq_ohlcv_dataset_id():
    """The registered dataset ID is exactly ``yfinance-eq-ohlcv``."""
    assert YFINANCE_EQ_OHLCV.id == "yfinance-eq-ohlcv"


def test_yfinance_eq_ohlcv_frequency():
    """Frequency is daily."""
    assert YFINANCE_EQ_OHLCV.frequency == Frequency.DAILY


def test_yfinance_eq_ohlcv_price_adjustment():
    """Price adjustment is split-and-dividend adjusted."""
    assert YFINANCE_EQ_OHLCV.price_adjustment == PriceAdjustment.SPLIT_AND_DIVIDEND_ADJUSTED


def test_yfinance_eq_ohlcv_date_timezone():
    """Date semantics use America/New_York."""
    assert YFINANCE_EQ_OHLCV.date_semantics.timezone == "America/New_York"
    assert YFINANCE_EQ_OHLCV.date_semantics.trading_date_format == "YYYY-MM-DD"


def test_yfinance_eq_ohlcv_relative_root_is_logical():
    """relative_root is a logical path placeholder, not a host path."""
    root = YFINANCE_EQ_OHLCV.relative_root
    assert not root.startswith("/"), "relative_root must not be an absolute path"
    assert not root.startswith("\\")
    assert "{TICKER}" in root


def test_yfinance_eq_ohlcv_fields_count_and_names():
    """All 8 OHLCV columns are present and in the expected order."""
    names = [f.name for f in YFINANCE_EQ_OHLCV.fields]
    expected = ["Open", "High", "Low", "Close", "Volume", "Dividends", "Stock Splits", "Date"]
    assert names == expected


def test_yfinance_eq_ohlcv_required_columns():
    """Open, High, Low, Close, Volume, Date are required; Dividends & Stock Splits optional."""
    required = {f.name for f in YFINANCE_EQ_OHLCV.fields if f.required}
    optional = {f.name for f in YFINANCE_EQ_OHLCV.fields if not f.required}
    assert required == {"Open", "High", "Low", "Close", "Volume", "Date"}
    assert optional == {"Dividends", "Stock Splits"}


def test_yfinance_eq_ohlcv_ohlcv_field_mapping():
    """OHLCV field names resolve to the default column names."""
    mapping = YFINANCE_EQ_OHLCV.ohlcv_fields
    assert mapping is not None
    assert mapping.open == "Open"
    assert mapping.high == "High"
    assert mapping.low == "Low"
    assert mapping.close == "Close"
    assert mapping.volume == "Volume"
    assert mapping.date == "Date"


def test_yfinance_eq_ohlcv_provenance():
    """Provenance is ``yfinance``."""
    assert YFINANCE_EQ_OHLCV.provenance == "yfinance"


def test_yfinance_eq_ohlcv_entity_type():
    """Entity type is ``equity``."""
    assert YFINANCE_EQ_OHLCV.entity_type == "equity"


# ---------------------------------------------------------------------------
# Tests — registry lookup
# ---------------------------------------------------------------------------


def test_registered_datasets_returns_list():
    """``registered_datasets()`` returns a list of ``DatasetDefinition``."""
    datasets = registered_datasets()
    assert isinstance(datasets, list)
    assert len(datasets) >= 1


def test_registered_datasets_contains_yfinance():
    """The registry contains ``yfinance-eq-ohlcv``."""
    ids = [ds.id for ds in registered_datasets()]
    assert "yfinance-eq-ohlcv" in ids


def test_get_dataset_definition_found():
    """``get_dataset_definition`` returns the definition for a known ID."""
    ds = get_dataset_definition("yfinance-eq-ohlcv")
    assert ds is not None
    assert ds.id == "yfinance-eq-ohlcv"


def test_get_dataset_definition_not_found():
    """``get_dataset_definition`` returns ``None`` for an unknown ID."""
    assert get_dataset_definition("nonexistent-dataset") is None


def test_no_duplicate_dataset_ids():
    """Registered dataset IDs are unique."""
    ids = [ds.id for ds in registered_datasets()]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------------------
# Tests — Pydantic model validation (happy path)
# ---------------------------------------------------------------------------


def test_valid_dataset_definition_parses():
    """A well-formed dict constructs a valid ``DatasetDefinition``."""
    ds = DatasetDefinition(
        id="test-dataset",
        name="Test",
        description="A test dataset.",
        dataset_type="ohlcv",
        frequency="1d",
        price_adjustment="split_and_dividend_adjusted",
        entity_type="equity",
        fields=DEFAULT_OHLCV_FIELD_SCHEMA,
        ohlcv_fields=OHLCVFieldSchema(),
        date_semantics={"timezone": "America/New_York", "trading_date_format": "YYYY-MM-DD"},
        relative_root="yfinance/{TICKER}/ohlcv",
        provenance="yfinance",
        currency="USD",
    )
    assert ds.id == "test-dataset"
    assert ds.status == DatasetStatus.ACTIVE


# ---------------------------------------------------------------------------
# Tests — validation failures (invalid / incomplete definitions)
# ---------------------------------------------------------------------------


class TestValidationFailures:
    """Ensure invalid or incomplete metadata raises clear validation errors."""

    def test_empty_id_rejected(self):
        with pytest.raises(Exception):  # Pydantic ValidationError
            DatasetDefinition(
                id="",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=DEFAULT_OHLCV_FIELD_SCHEMA,
                date_semantics={"timezone": "America/New_York"},
                relative_root="root",
                provenance="prov",
            )

    def test_id_pattern_rejected(self):
        """Dataset ID must match ``^[a-z0-9][a-z0-9\\-_]*$``."""
        with pytest.raises(Exception):
            DatasetDefinition(
                id="INVALID_ID",  # uppercase
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=DEFAULT_OHLCV_FIELD_SCHEMA,
                date_semantics={"timezone": "America/New_York"},
                relative_root="root",
                provenance="prov",
            )

    def test_empty_fields_rejected(self):
        with pytest.raises(Exception):
            DatasetDefinition(
                id="test",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=[],
                date_semantics={"timezone": "America/New_York"},
                relative_root="root",
                provenance="prov",
            )

    def test_no_required_field_rejected(self):
        """All fields optional → rejected."""
        no_required = [FieldSchema(name="x", data_type="DOUBLE", required=False)]
        with pytest.raises(Exception):
            DatasetDefinition(
                id="test",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=no_required,
                date_semantics={"timezone": "America/New_York"},
                relative_root="root",
                provenance="prov",
            )

    def test_absolute_path_rejected(self):
        """relative_root must not be an absolute host path."""
        with pytest.raises(Exception):
            DatasetDefinition(
                id="test",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=DEFAULT_OHLCV_FIELD_SCHEMA,
                date_semantics={"timezone": "America/New_York"},
                relative_root="/absolute/host/path",
                provenance="prov",
            )

    def test_backslash_path_rejected(self):
        """Windows-style absolute paths are rejected."""
        with pytest.raises(Exception):
            DatasetDefinition(
                id="test",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=DEFAULT_OHLCV_FIELD_SCHEMA,
                date_semantics={"timezone": "America/New_York"},
                relative_root="\\server\\share",
                provenance="prov",
            )

    def test_invalid_timezone_rejected(self):
        """Malformed IANA timezone strings are rejected."""
        with pytest.raises(Exception):
            DatasetDefinition(
                id="test",
                name="Test",
                description="x",
                dataset_type="ohlcv",
                frequency="1d",
                entity_type="equity",
                fields=DEFAULT_OHLCV_FIELD_SCHEMA,
                date_semantics={"timezone": "not-a-timezone"},
                relative_root="root",
                provenance="prov",
            )

    def test_missing_required_field_schema_rejected(self):
        """A field missing its name is rejected."""
        with pytest.raises(Exception):
            FieldSchema(name="", data_type="DOUBLE", required=True)

    def test_extra_field_rejected(self):
        """Extra attributes are forbidden."""
        with pytest.raises(Exception):
            FieldSchema.model_validate(
                {"name": "Open", "data_type": "DOUBLE", "required": True, "extra_key": "oops"}
            )

    def test_extra_dataset_field_rejected(self):
        """Extra attributes on DatasetDefinition are forbidden."""
        with pytest.raises(Exception):
            DatasetDefinition.model_validate(
                {
                    "id": "test",
                    "name": "Test",
                    "description": "x",
                    "dataset_type": "ohlcv",
                    "frequency": "1d",
                    "entity_type": "equity",
                    "fields": DEFAULT_OHLCV_FIELD_SCHEMA,
                    "date_semantics": {"timezone": "America/New_York"},
                    "relative_root": "root",
                    "provenance": "prov",
                    "extra_field": "oops",
                }
            )


# ---------------------------------------------------------------------------
# Tests — dataset-specific semantics preserved independently
# ---------------------------------------------------------------------------


def test_dataset_specific_semantics_preserved():
    """Each dataset definition retains its own frequency, adjustment, timezone."""
    ds = get_dataset_definition("yfinance-eq-ohlcv")
    assert ds is not None
    assert ds.frequency == Frequency.DAILY
    assert ds.price_adjustment == PriceAdjustment.SPLIT_AND_DIVIDEND_ADJUSTED
    assert ds.date_semantics.timezone == "America/New_York"
    assert ds.fields[0].name == "Open"
    assert ds.fields[0].data_type == "DOUBLE"
    assert ds.ohlcv_fields is not None
    assert ds.ohlcv_fields.open == "Open"


def test_dataset_semantics_not_forced_universal():
    """A custom dataset definition can have different semantics."""
    custom = DatasetDefinition(
        id="custom-daily",
        name="Custom",
        description="Custom dataset.",
        dataset_type="ohlcv",
        frequency="1h",
        price_adjustment=PriceAdjustment.UNSPLIT_ADJUSTED,
        entity_type="equity",
        fields=DEFAULT_OHLCV_FIELD_SCHEMA,
        ohlcv_fields=OHLCVFieldSchema(),
        date_semantics={"timezone": "Asia/Tokyo", "trading_date_format": "YYYY-MM-DD"},
        relative_root="custom/{TICKER}/ohlcv",
        provenance="custom",
        currency="JPY",
    )
    assert custom.frequency == "1h"
    assert custom.price_adjustment == PriceAdjustment.UNSPLIT_ADJUSTED
    assert custom.date_semantics.timezone == "Asia/Tokyo"
    assert custom.currency == "JPY"


# ---------------------------------------------------------------------------
# Tests — logical-vs-physical path separation
# ---------------------------------------------------------------------------


def test_no_physical_path_in_dataset_definition():
    """DatasetDefinition never exposes a host filesystem path."""
    ds = get_dataset_definition("yfinance-eq-ohlcv")
    assert ds is not None
    # The relative_root must not contain an absolute host path
    assert not ds.relative_root.startswith("/")
    assert not ds.relative_root.startswith("\\")
    # The relative_root must contain a template placeholder
    assert "{" in ds.relative_root
    # Ensure no field in fields has a host path
    for field in ds.fields:
        assert not field.name.startswith("/")
        assert not field.data_type.startswith("/")


def test_model_dump_does_not_expose_physical_paths():
    """Serializing the dataset definition to a dict contains no host paths."""
    ds = get_dataset_definition("yfinance-eq-ohlcv")
    assert ds is not None
    dumped = ds.model_dump()
    for key, value in dumped.items():
        if isinstance(value, str):
            assert not value.startswith("/"), f"Host path leaked in {key}: {value!r}"
        elif isinstance(value, dict):
            for sub_key, sub_value in value.items():
                if isinstance(sub_value, str) and sub_value.startswith("/"):
                    pytest.fail(f"Host path leaked in {key}.{sub_key}: {sub_value!r}")
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    for sub_key, sub_value in item.items():
                        if isinstance(sub_value, str) and sub_value.startswith("/"):
                            pytest.fail(f"Host path leaked in {key}[].{sub_key}: {sub_value!r}")


def test_logical_vs_physical_separate():
    """The logical relative_root is distinct from any physical path concept."""
    ds = get_dataset_definition("yfinance-eq-ohlcv")
    assert ds is not None
    # relative_root uses a template placeholder
    assert "{TICKER}" in ds.relative_root
    # No field stores a raw host filesystem path
    assert "market_data" not in ds.relative_root.lower()


# ---------------------------------------------------------------------------
# Tests — Parquet file validation against expected schema
# ---------------------------------------------------------------------------


class TestParquetSchemaValidation:
    """Validate that Parquet files match the expected OHLCV schema."""

    def test_valid_ohlcv_parquet_matches_schema(self, tmp_path: Path) -> None:
        """A well-formed OHLCV parquet file passes field checks."""
        pf = tmp_path / "ohlcv.parquet"
        _make_parquet(
            pf,
            {
                "Open": [100.0],
                "High": [105.0],
                "Low": [98.0],
                "Close": [103.0],
                "Volume": [1000000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],  # nanoseconds placeholder
            },
        )

        pqf = pq.ParquetFile(str(pf))
        actual_columns = set(pqf.schema_arrow.names)
        expected_columns = {f.name for f in YFINANCE_EQ_OHLCV.fields}
        for col in expected_columns:
            assert col in actual_columns, f"Missing column: {col}"

    def test_parquet_missing_required_column_fails(self, tmp_path: Path) -> None:
        """A parquet file missing a required column fails validation."""
        pf = tmp_path / "missing_col.parquet"
        _make_parquet(
            pf,
            {
                "Open": [100.0],
                "High": [105.0],
                "Low": [98.0],
                "Close": [103.0],
                "Volume": [1000000],
                # Missing "Date"
            },
        )

        pqf = pq.ParquetFile(str(pf))
        actual_columns = set(pqf.schema_arrow.names)
        # Date is required
        assert "Date" not in actual_columns
        required = {f.name for f in YFINANCE_EQ_OHLCV.fields if f.required}
        assert not required.issubset(actual_columns)

    def test_empty_parquet_has_no_rows(self, tmp_path: Path) -> None:
        """An empty placeholder parquet file has 0 rows."""
        pf = tmp_path / "empty.parquet"
        # Create a true 0-row table
        pa.schema([("__index_level_0__", pa.int64())])
        table = pa.table({"__index_level_0__": pa.array([], type=pa.int64())})
        pq.write_table(table, str(pf))

        pqf = pq.ParquetFile(str(pf))
        assert pqf.metadata.num_rows == 0

    def test_non_empty_parquet_has_rows(self, tmp_path: Path) -> None:
        """A real OHLCV parquet file has rows."""
        pf = tmp_path / "real.parquet"
        _make_parquet(
            pf,
            {
                "Open": [100.0],
                "High": [105.0],
                "Low": [98.0],
                "Close": [103.0],
                "Volume": [1000000],
                "Date": [1700000000000000000],
            },
            num_rows=5,
        )

        pqf = pq.ParquetFile(str(pf))
        assert pqf.metadata.num_rows > 0


# ===========================================================================
# MV-006 — Discovery and validation tests
# ===========================================================================


class TestDiscoveryValidSnapshot:
    """Catalog reports yfinance-eq-ohlcv availability with valid asset count."""

    def test_valid_single_file(self, tmp_path: Path) -> None:
        """A ticker with one valid parquet file is discovered as valid."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "AAPL"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)

        pf = date_dir / "ohlcv_AAPL_2025-01-01.parquet"
        _make_parquet(
            pf,
            {
                "Open": [100.0],
                "High": [105.0],
                "Low": [98.0],
                "Close": [103.0],
                "Volume": [1000000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=100,
        )

        from market_visualizer.catalog.discovery import (
            _cache,
            _scan_ticker_directories,
            discover_dataset,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        ticker_infos, diagnostics = _scan_ticker_directories(lake_root, YFINANCE_EQ_OHLCV)

        assert len(ticker_infos) == 1
        assert ticker_infos[0].status.value == "valid"
        assert ticker_infos[0].provider_symbol == "AAPL"
        assert ticker_infos[0].asset_id == "yfinance:AAPL"
        assert ticker_infos[0].latest_valid_snapshot is not None
        assert ticker_infos[0].latest_valid_snapshot.row_count == 100
        assert len(diagnostics) == 0

        # Cached result via discover_dataset
        _cache.clear()
        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result.total_tickers_scanned == 1
        assert result.valid_tickers == 1
        assert result.empty_tickers == 0
        assert result.snapshots_discovered == 1
        assert "yfinance:AAPL" in result.assets
        assert result.availability.value == "active"


class TestDiscoveryMultiSnapshot:
    """Multi-snapshot tickers resolve to the single latest valid snapshot."""

    def test_multi_snapshot_selects_newest_valid(self, tmp_path: Path) -> None:
        """Latest (newest-date) valid snapshot is selected over older ones."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "MSFT"

        # Oldest snapshot: 2025-01-01 (100 rows)
        date_dir_old = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir_old.mkdir(parents=True)
        _make_parquet(
            date_dir_old / "ohlcv_MSFT_2025-01-01.parquet",
            {
                "Open": [200.0],
                "High": [210.0],
                "Low": [195.0],
                "Close": [208.0],
                "Volume": [2000000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=100,
        )

        # Middle snapshot: 2025-01-02 (150 rows)
        date_dir_mid = ticker_dir / "ohlcv" / "2025-01-02"
        date_dir_mid.mkdir(parents=True)
        _make_parquet(
            date_dir_mid / "ohlcv_MSFT_2025-01-02.parquet",
            {
                "Open": [205.0],
                "High": [215.0],
                "Low": [200.0],
                "Close": [212.0],
                "Volume": [1500000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=150,
        )

        # Newest snapshot: 2025-01-03 (200 rows)
        date_dir_new = ticker_dir / "ohlcv" / "2025-01-03"
        date_dir_new.mkdir(parents=True)
        _make_parquet(
            date_dir_new / "ohlcv_MSFT_2025-01-03.parquet",
            {
                "Open": [210.0],
                "High": [220.0],
                "Low": [205.0],
                "Close": [218.0],
                "Volume": [1800000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=200,
        )

        from market_visualizer.catalog.discovery import (
            _scan_ticker_directories,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        ticker_infos, _ = _scan_ticker_directories(lake_root, YFINANCE_EQ_OHLCV)

        assert len(ticker_infos) == 1
        info = ticker_infos[0]
        assert info.status.value == "valid"
        assert info.latest_valid_snapshot.snapshot_date == "2025-01-03"
        assert info.latest_valid_snapshot.row_count == 200
        assert len(info.all_snapshots) == 3
        # Snapshots are ordered newest first
        assert info.all_snapshots[0].snapshot_date == "2025-01-03"
        assert info.all_snapshots[1].snapshot_date == "2025-01-02"
        assert info.all_snapshots[2].snapshot_date == "2025-01-01"


class TestDiscoveryEmptyPlaceholder:
    """Newer 0-row placeholder files are skipped cleanly."""

    def test_newer_empty_placeholder_fallback(self, tmp_path: Path) -> None:
        """Empty placeholder in newer date falls back to older valid snapshot."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "AAPL"

        # Older valid snapshot: 2025-01-01 (500 rows)
        date_dir_old = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir_old.mkdir(parents=True)
        _make_parquet(
            date_dir_old / "ohlcv_AAPL_2025-01-01.parquet",
            {
                "Open": [150.0],
                "High": [155.0],
                "Low": [148.0],
                "Close": [153.0],
                "Volume": [5000000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=500,
        )

        # Newer empty placeholder: 2025-01-03 (0 rows)
        date_dir_new = ticker_dir / "ohlcv" / "2025-01-03"
        date_dir_new.mkdir(parents=True)
        table = pa.table({"__index_level_0__": pa.array([], type=pa.int64())})
        pq.write_table(table, str(date_dir_new / "ohlcv_AAPL_2025-01-03.parquet"))

        from market_visualizer.catalog.discovery import (
            _cache,
            _scan_ticker_directories,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        ticker_infos, diagnostics = _scan_ticker_directories(lake_root, YFINANCE_EQ_OHLCV)

        assert len(ticker_infos) == 1
        info = ticker_infos[0]
        assert info.status.value == "valid"
        assert info.latest_valid_snapshot.snapshot_date == "2025-01-01"
        assert info.latest_valid_snapshot.row_count == 500
        assert len(info.all_snapshots) == 2

        # The empty placeholder should appear in diagnostics
        empty_diags = [d for d in diagnostics if d.reason == "EMPTY_PLACEHOLDER"]
        assert len(empty_diags) == 1
        assert empty_diags[0].ticker == "AAPL"
        assert empty_diags[0].severity == "warning"

        # Discovery result reflects the skipped placeholder
        _cache.clear()
        from market_visualizer.catalog.discovery import discover_dataset

        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result.empty_placeholders_skipped == 1
        assert result.valid_tickers == 1
        assert result.total_tickers_scanned == 1


class TestDiscoveryMissingColumns:
    """Files missing required columns are flagged as invalid schema."""

    def test_missing_required_columns(self, tmp_path: Path) -> None:
        """Parquet with rows but missing OHLCV columns → invalid_schema."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "BAD"

        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)

        # Has rows but missing Open, High, Low, Close, Date
        _make_parquet(
            date_dir / "ohlcv_BAD_2025-01-01.parquet",
            {
                "Volume": [1000000],
                "Price": [99.0],
                "Name": ["BAD"],
            },
            num_rows=50,
        )

        from market_visualizer.catalog.discovery import (
            _cache,
            _scan_ticker_directories,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        ticker_infos, diagnostics = _scan_ticker_directories(lake_root, YFINANCE_EQ_OHLCV)

        assert len(ticker_infos) == 1
        info = ticker_infos[0]
        assert info.status.value == "no_valid_snapshot"
        assert info.latest_valid_snapshot is None

        # Should have an INVALID_SCHEMA diagnostic
        invalid_diags = [d for d in diagnostics if d.reason == "INVALID_SCHEMA"]
        assert len(invalid_diags) == 1
        assert invalid_diags[0].ticker == "BAD"
        assert invalid_diags[0].severity == "error"

        # Discovery result
        _cache.clear()
        from market_visualizer.catalog.discovery import discover_dataset

        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result.valid_tickers == 0
        assert result.empty_tickers == 1
        assert result.invalid_schemas_skipped == 1


class TestDiscoveryTOAffix:
    """TICKER and TICKER.TO resolve as distinct assets with verbatim provider_symbol."""

    def test_dot_to_suffix_separation(self, tmp_path: Path) -> None:
        """AAPL and AAPL.TO are distinct assets."""
        lake_root = tmp_path / "lake"

        for ticker in ["AAPL", "AAPL.TO"]:
            ticker_dir = lake_root / "yfinance" / ticker
            date_dir = ticker_dir / "ohlcv" / "2025-06-15"
            date_dir.mkdir(parents=True)
            _make_parquet(
                date_dir / f"ohlcv_{ticker}_2025-06-15.parquet",
                {
                    "Open": [100.0],
                    "High": [105.0],
                    "Low": [98.0],
                    "Close": [103.0],
                    "Volume": [1000000],
                    "Dividends": [0.0],
                    "Stock Splits": [0.0],
                    "Date": [1700000000000000000],
                },
                num_rows=50,
            )

        from market_visualizer.catalog.discovery import (
            _cache,
            _scan_ticker_directories,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        ticker_infos, _ = _scan_ticker_directories(lake_root, YFINANCE_EQ_OHLCV)

        assert len(ticker_infos) == 2

        aapl = next(t for t in ticker_infos if t.provider_symbol == "AAPL")
        aapl_to = next(t for t in ticker_infos if t.provider_symbol == "AAPL.TO")

        assert aapl.asset_id == "yfinance:AAPL"
        assert aapl_to.asset_id == "yfinance:AAPL.TO"
        assert aapl.status.value == "valid"
        assert aapl_to.status.value == "valid"

        # Both should appear in the discovery result
        _cache.clear()
        from market_visualizer.catalog.discovery import discover_dataset

        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result.valid_tickers == 2
        assert "yfinance:AAPL" in result.assets
        assert "yfinance:AAPL.TO" in result.assets


class TestDiscoveryMissingLakeRoot:
    """Missing lake root returns NOT_CONFIGURED diagnostics."""

    def test_missing_lake_root(self, tmp_path: Path) -> None:
        """Non-existent lake root returns structured error diagnostic."""
        from market_visualizer.catalog.discovery import _cache

        _cache.clear()
        fake_root = tmp_path / "nonexistent_lake"

        from market_visualizer.catalog.discovery import discover_dataset
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=fake_root)

        assert result.dataset_id == "yfinance-eq-ohlcv"
        assert result.total_tickers_scanned == 0
        assert result.valid_tickers == 0
        assert result.availability.value == "not_configured"
        assert len(result.diagnostics) == 1
        assert result.diagnostics[0].reason == "LAKE_NOT_FOUND"
        assert result.diagnostics[0].severity == "error"


class TestDiscoveryCache:
    """Discovery is cached in memory and supports explicit refresh."""

    def test_cache_populated_on_discover(self, tmp_path: Path) -> None:
        """First discover_dataset populates the cache."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "CACHE"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        _make_parquet(
            date_dir / "ohlcv_CACHE_2025-01-01.parquet",
            {
                "Open": [50.0],
                "High": [55.0],
                "Low": [48.0],
                "Close": [53.0],
                "Volume": [500000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=10,
        )

        from market_visualizer.catalog.discovery import (
            _cache,
            discover_dataset,
            get_discovery_result,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        _cache.clear()
        assert get_discovery_result("yfinance-eq-ohlcv") is None

        result = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        cached = get_discovery_result("yfinance-eq-ohlcv")
        assert cached is not None
        assert cached.valid_tickers == result.valid_tickers
        assert _cache.is_discovered()

    def test_cache_returned_without_refresh(self, tmp_path: Path) -> None:
        """Second call without force_refresh returns the cached result."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "REFRESH"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        _make_parquet(
            date_dir / "ohlcv_REFRESH_2025-01-01.parquet",
            {
                "Open": [75.0],
                "High": [80.0],
                "Low": [72.0],
                "Close": [78.0],
                "Volume": [750000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=20,
        )

        from market_visualizer.catalog.discovery import (
            _cache,
            discover_dataset,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        _cache.clear()
        result1 = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result1.valid_tickers == 1

        # Second call returns cache (same object)
        result2 = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result2 is result1  # Same cached object

    def test_force_refresh_clears_cache(self, tmp_path: Path) -> None:
        """force_refresh=True invalidates cache and re-scans."""
        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "REFRESH2"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        _make_parquet(
            date_dir / "ohlcv_REFRESH2_2025-01-01.parquet",
            {
                "Open": [30.0],
                "High": [35.0],
                "Low": [28.0],
                "Close": [33.0],
                "Volume": [300000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=15,
        )

        from market_visualizer.catalog.discovery import (
            _cache,
            discover_dataset,
            refresh_discovery,
        )
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        _cache.clear()
        result1 = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result1.valid_tickers == 1

        # Refresh should clear and re-discover
        refresh_discovery("yfinance-eq-ohlcv", lake_root=lake_root)
        result2 = discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)
        assert result2 is not result1  # Fresh result, not cached
        assert result2.valid_tickers == 1


class TestReadOnlyLake:
    """Discovery is read-only and lake verification works correctly."""

    def test_read_only_lake_verified(self, tmp_path: Path) -> None:
        """verify_read_only returns True for read-only or nonexistent paths."""
        from market_visualizer.catalog.discovery import verify_read_only

        # Nonexistent path → True (nothing to write to)
        assert verify_read_only(tmp_path / "no_such_path") is True

        # Writable temp dir → False (we could write), and no files created
        writable = tmp_path / "writable"
        writable.mkdir()
        assert verify_read_only(writable) is False
        assert list(writable.iterdir()) == []

        # Read-only dir → True
        readonly = tmp_path / "readonly"
        readonly.mkdir()
        readonly.chmod(0o555)
        try:
            assert verify_read_only(readonly) is True
        finally:
            readonly.chmod(0o755)

    def test_discovery_is_read_only(self, tmp_path: Path) -> None:
        """Discovering does not modify lake contents (no files added)."""
        import os

        from market_visualizer.catalog.discovery import discover_dataset
        from market_visualizer.catalog.registry import YFINANCE_EQ_OHLCV

        lake_root = tmp_path / "lake"
        ticker_dir = lake_root / "yfinance" / "READONLY"
        date_dir = ticker_dir / "ohlcv" / "2025-01-01"
        date_dir.mkdir(parents=True)
        _make_parquet(
            date_dir / "ohlcv_READONLY_2025-01-01.parquet",
            {
                "Open": [10.0],
                "High": [15.0],
                "Low": [8.0],
                "Close": [13.0],
                "Volume": [100000],
                "Dividends": [0.0],
                "Stock Splits": [0.0],
                "Date": [1700000000000000000],
            },
            num_rows=5,
        )

        # Count files before discovery
        files_before = set()
        for root, dirs, files in os.walk(lake_root):
            files_before.update(files)

        discover_dataset(YFINANCE_EQ_OHLCV, lake_root=lake_root)

        # Count files after discovery
        files_after = set()
        for root, dirs, files in os.walk(lake_root):
            files_after.update(files)

        assert files_before == files_after, "Discovery should not modify the lake"
