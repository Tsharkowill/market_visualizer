"""Cross-asset comparison analytics (MV-016).

Pure-Python, no FastAPI dependency.  Importable directly from scripts/notebooks.

Exports: visualizers and comparison engines:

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
    compute_return_correlation,
    compute_rolling_correlation,
    CorrelationMatrixEntry,
    PairwiseCorrelationMatrix,
    RollingCorrelationSeries,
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
    Normalization,
)
from market_visualizer.analytics.comparisons.normalization import (
    normalize_series,
)

__all__ = [
    # Models
    "Alignment",
    "ComparisonResult",
    "ComparisonSeries",
    "ComparisonSeriesMetadata",
    "ComparisonWarning",
    "Normalization",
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
