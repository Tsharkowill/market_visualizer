"""Application service for dataset catalog listing and detail lookups.

Orchestrates catalog registry + discovery to answer:
- Which datasets exist and their availability?
- What is the metadata and discovery result for a given dataset?

No FastAPI or HTTP objects — importable from any Python client.
"""

from market_visualizer.catalog.discovery import discover_dataset, ensure_discovery
from market_visualizer.catalog.registry import get_dataset_definition, registered_datasets


def list_datasets() -> list[dict]:
    """Return a summary of all registered datasets with availability status.

    Returns a list of dicts (safe for JSON serialization) containing:
    - dataset_id, name, description, dataset_type, frequency
    - status, coverage_start, coverage_end
    - availability (computed from discovery result)
    - total_assets (from discovery, 0 if not yet discovered)
    """
    ensure_discovery()
    datasets = registered_datasets()
    results = []
    for ds in datasets:
        discovery = discover_dataset(ds)
        results.append(
            {
                "dataset_id": ds.id,
                "name": ds.name,
                "description": ds.description,
                "dataset_type": ds.dataset_type.value,
                "frequency": ds.frequency.value,
                "price_adjustment": ds.price_adjustment.value if ds.price_adjustment else None,
                "entity_type": ds.entity_type,
                "status": ds.status.value,
                "provenance": ds.provenance,
                "currency": ds.currency,
                "coverage_start": ds.coverage_start,
                "coverage_end": ds.coverage_end,
                "availability": discovery.availability.value,
                "total_assets": discovery.valid_tickers,
            }
        )
    return results


def get_dataset_detail(dataset_id: str) -> dict | None:
    """Return full metadata + discovery result for a single dataset.

    Returns ``None`` if the dataset_id is not registered.

    The response contains:
    - dataset metadata (definition fields)
    - discovery diagnostics summary (no raw host paths, no SQL)
    - coverage / availability info
    - total asset count and snapshot stats
    """
    ds_def = get_dataset_definition(dataset_id)
    if ds_def is None:
        return None

    ensure_discovery(dataset_id)
    discovery = discover_dataset(ds_def)

    # Build diagnostics summary without leaking host paths
    diag_summary = {
        "total_diagnostics": len(discovery.diagnostics),
        "warnings": sum(1 for d in discovery.diagnostics if d.severity == "warning"),
        "errors": sum(1 for d in discovery.diagnostics if d.severity == "error"),
        "empty_placeholders_skipped": discovery.empty_placeholders_skipped,
        "invalid_schemas_skipped": discovery.invalid_schemas_skipped,
    }

    return {
        "dataset_id": ds_def.id,
        "name": ds_def.name,
        "description": ds_def.description,
        "dataset_type": ds_def.dataset_type.value,
        "frequency": ds_def.frequency.value,
        "price_adjustment": ds_def.price_adjustment.value if ds_def.price_adjustment else None,
        "entity_type": ds_def.entity_type,
        "status": ds_def.status.value,
        "provenance": ds_def.provenance,
        "currency": ds_def.currency,
        "coverage_start": ds_def.coverage_start,
        "coverage_end": ds_def.coverage_end,
        "fields": [
            {
                "name": f.name,
                "data_type": f.data_type,
                "description": f.description,
                "required": f.required,
            }
            for f in ds_def.fields
        ],
        "date_semantics": {
            "timezone": ds_def.date_semantics.timezone,
            "trading_date_format": ds_def.date_semantics.trading_date_format,
        },
        "availability": discovery.availability.value,
        "total_assets": discovery.valid_tickers,
        "total_tickers_scanned": discovery.total_tickers_scanned,
        "empty_tickers": discovery.empty_tickers,
        "snapshots_discovered": discovery.snapshots_discovered,
        "diagnostics_summary": diag_summary,
    }
