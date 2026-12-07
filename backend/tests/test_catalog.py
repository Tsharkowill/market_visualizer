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
    assert "{" in ds.relative_root or ds.relative_root.endswith("ohlcv")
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
