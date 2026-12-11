"""Cross-asset comparison analytics (MV-016).

Pure-Python, no FastAPI dependency. Importable directly from scripts/notebooks.

Exports:
- ``ComparisonAlignment``
- ``ComparisonSeries``
- ``ComparisonSeriesMetadata``
- ``ComparisonWarning``
- ``CorrelationMatrixEntry``
- ``PairwiseCorrelationMatrix``
- ``RollingCorrelationSeries``
- ``ComparisonResult``
- ``align_series``
- ``normalize_series``
- ``compute_return_correlation``
- ``compute_rolling_correlation``
- ``compare_assets``
"""

from market_visualizer.analytics.comparisons.alignment import (
    align_series,
)
from market_visualizer.analytics.comparisons.correlations import (
    PairwiseCorrelationMatrix,
    RollingCorrelationSeries,
    compute_return_correlation,
    compute_rolling_correlation,
)
from market_visualizer.analytics.comparisons.engine import (
    compare_assets,
)
from market_visualizer.analytics.comparisons.models import (
    ComparisonAlignment,
    ComparisonResult,
    ComparisonSeries,
    ComparisonSeriesMetadata,
    ComparisonWarning,
    CorrelationMatrixEntry,
    Normalization,
    WarningCode,
)
from market_visualizer.analytics.comparisons.normalization import (
    NormalizedSeries,
    normalize_series,
)

__all__ = [
    # Models
    "ComparisonAlignment",
    "ComparisonResult",
    "ComparisonSeries",
    "ComparisonSeriesMetadata",
    "ComparisonWarning",
    "NormalizedSeries",
    "Normalization",
    "WarningCode",
    "CorrelationMatrixEntry",
    "PairwiseCorrelationMatrix",
    "RollingCorrelationSeries",
    # Engine
    "compare_assets",
    # Alignment
    "align_series",
    # Normalization
    "normalize_series",
    # Correlations
    "compute_return_correlation",
    "compute_rolling_correlation",
]
