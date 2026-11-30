# Market Visualizer — Product Requirements Document

**Status:** Initial MVP specification

## 1. Overview

Market Visualizer is a local-first application for exploring financial markets, discovering investment research candidates, comparing datasets, and investigating market behaviour through flexible visualizations.

It consumes an existing market-data lake as its source of truth and provides reusable analytical tools, configurable visualizations, saved workspaces, and Python interoperability.

The goal is to help move from a broad universe of assets toward focused research questions without imposing a rigid workflow.

### Product boundaries

The application is a research and visualization tool. It will not:

- Execute trades or interact with brokerage accounts.
- Make automated investment decisions.
- Replace the existing market-data ingestion pipeline.
- Require an LLM or AI service at runtime.
- Execute arbitrary user-provided code.
- Provide an in-app Python notebook environment.

## 2. Core Workflow

The application should support a flexible research process:

1. Discover assets and datasets.
2. Narrow candidates using classifications, tags, and quantitative filters.
3. Investigate market behaviour.
4. Compare assets and datasets.
5. Explore patterns through visualizations.
6. Save useful collections and workspaces.
7. Export data for deeper research in Python or Jupyter.

Users should be able to move freely between these activities.

## 3. Application Structure

Initial navigation:

- **Home / Overview:** Market and research context.
- **Market Explorer:** Discover, filter, and organize assets.
- **Visualization Studio:** Create standalone visualizations.
- **Workspaces:** Manage saved dashboards and research environments.
- **Classifications:** Browse provider classifications and manage custom tags.

The application should support three equally important usage modes:

1. Dedicated tools.
2. Standalone visualizations.
3. Custom workspaces composed of reusable visualization components.

Workspaces store configurations and references to data, not copies of market datasets.

## 4. Core Capabilities

### 4.1 Dataset Discovery

Provide a central dataset catalog describing:

- Dataset identity and type.
- Associated assets or entities.
- Available fields and schemas.
- Frequency and historical coverage.
- Units, provenance, and relevant metadata.

Use explicit metadata definitions combined with discovery and validation of actual files. Support different dataset schemas without forcing everything into one universal structure.

### 4.2 Asset Discovery

Market Explorer should support discovery through:

- Provider classifications such as exchange, sector, and industry.
- User-defined custom tags.
- Quantitative screening and filters.
- Market behaviour and calculated metrics.
- Combinations of these criteria.

Support reusable asset collections and watchlists.

### 4.3 Classifications and Tags

Maintain three distinct classification types:

- **Provider classifications:** Exchange, sector, industry, and other externally supplied metadata.
- **Custom tags:** User-defined categories such as biotechnology, AI infrastructure, nuclear energy, and data centres.
- **Dynamic classifications:** Data-driven categories such as high momentum or elevated volatility.

Custom tags must support many-to-many asset relationships.

The architecture should accommodate future AI-assisted tagging, including evidence, source, confidence, provenance, and review status. AI suggestions must require human approval. This workflow is not part of the initial MVP.

### 4.4 Visualizations

Provide reusable, configurable visualization components, including:

- Time series, candlestick, OHLCV, line, and area charts.
- Comparative and normalized performance charts.
- Scatter plots, histograms, and distributions.
- Correlation matrices and heatmaps.
- Treemaps, rankings, and tables.
- Screening results.

The visualization system should be general-purpose rather than limited to conventional financial charts.

### 4.5 Analytics

Provide reusable backend calculations independent of visualization components.

Initial calculations:

- SMA and EMA.
- RSI.
- Percentage returns.
- Rolling volatility.
- Drawdowns.
- Correlations.

Parameters should be configurable. Future capabilities may include custom indicators, formulas, and screening conditions. Arbitrary code execution is outside the MVP.

### 4.6 Comparisons and Transformations

Support comparisons across equities, ETFs, indexes, cryptocurrencies, macroeconomic indicators, and other available datasets.

Account for differences in date ranges, frequencies, units, timestamps, and missing observations.

Provide configurable transformations with sensible defaults, including:

- Frequency alignment and resampling.
- Normalization and percentage changes.
- Rolling calculations.
- Date alignment and missing-data handling.

Original data must remain unchanged.

### 4.7 Workspaces and Persistence

Users should be able to create and save configurable workspaces containing reusable visualization components.

Persist:

- Workspace layouts and component configurations.
- Dataset and asset references.
- Saved asset collections and watchlists.
- Custom tags and their relationships.
- Application metadata and configuration.

Initial persistence should use SQLite for application metadata. Market datasets remain in the existing data lake.

Intentional manual saves are sufficient; automatic research activity history is not required.

## 5. Data and Interoperability

### Existing Data

The existing Parquet-based market-data lake is the source of truth.

Current datasets include:

- Daily equity OHLCV.
- Daily cryptocurrency OHLCV.
- FRED macroeconomic data.

Future datasets may include fundamentals, on-chain data, ownership and flows, and alternative datasets.

### Data Access

Use DuckDB to query Parquet data.

The backend provides a controlled data access interface. The frontend must not access the filesystem or execute arbitrary SQL.

Mount the data lake read-only wherever practical.

### Export and Python

Support CSV and Parquet exports of underlying visualization and analytical data.

Provide a documented Python-accessible interface for retrieving datasets and analytical results. Preserve relevant identifiers, timestamps, units, and metadata.

Notebook execution is outside the application.

## 6. Technical Direction

The application should be a modular monolith.

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React + TypeScript | UI, interactions, workspaces |
| Visualization | D3 | Charts, scales, layouts, rendering |
| Backend | Python + FastAPI | API and application services |
| Analytics | Python | Calculations and transformations |
| Data access | DuckDB | Query Parquet datasets |
| App metadata | SQLite | Tags, collections, workspaces |

The backend is the authoritative analytical engine. It handles dataset retrieval, transformations, calculations, screening, comparisons, and preparation of visualization data.

Analytical logic must remain separate from API route handlers so it can be reused by scripts and external Python workflows.

Use FastAPI/Pydantic and OpenAPI to define API contracts and generate corresponding TypeScript types. Avoid manually maintaining duplicate frontend and backend contracts.

Use REST for normal requests. Long-running operations may use simple background jobs with Server-Sent Events (SSE) for progress notifications. Avoid external queues or brokers unless actual requirements justify them.

## 7. Deployment and Security

- Local-first, single-user application.
- Hosted on the mini PC using Docker.
- Accessible through a local browser and Tailscale.
- No public hosting or internet-facing service required.
- Application state persisted outside the container.
- Existing data lake mounted read-only where possible.
- Runtime independent of the Pi coding agent and LLM services.

Multi-user support is not required initially, but the architecture should not unnecessarily prevent it later.

## 8. MVP Scope

The initial usable application should deliver:

1. Dataset catalog and discovery.
2. Asset browsing and filtering.
3. Provider classifications and custom tags.
4. Saved asset collections and watchlists.
5. Configurable charts and visualizations.
6. Cross-asset and cross-dataset comparisons.
7. Initial built-in analytical calculations.
8. Configurable saved workspaces.
9. CSV and Parquet exports.
10. Documented Python access.

### First Vertical Slice

Prioritize getting a working visualization connected to real market data before expanding the application.

The first milestone should establish:

1. Frontend and backend foundations.
2. Verified integration with the existing data lake.
3. Dataset discovery and DuckDB access.
4. An OHLCV API endpoint.
5. A reusable D3 time-series chart.
6. The chart displaying actual backend data.

## 9. Future Capabilities

Keep the architecture extensible for:

- AI-assisted tagging and news/filing enrichment.
- Dynamic classifications.
- Custom indicators and formulas.
- Custom D3 visualizations.
- Saved standalone visualizations and screening configurations.
- More advanced asset research tools.
- Additional market and alternative datasets.

These should not complicate the initial implementation without a demonstrated need.

## 10. Development Principles

1. **Simplicity first:** Introduce complexity only when it provides real value.
2. **Modular design:** Clear boundaries without premature microservices.
3. **Shared data source:** The existing data lake remains authoritative.
4. **Reusable analytics:** Calculations should not be duplicated across visualizations.
5. **Explicit contracts:** Validate APIs and generate frontend types.
6. **Incremental delivery:** Implement narrow, independently verifiable tickets.
7. **Visible testing:** Make tests and their outputs understandable and reviewable.
8. **User-controlled changes:** No automatic commits, pushes, merges, or unrelated modifications.

## 11. Definition of Success

The MVP is successful when the user can discover and filter assets, compare real datasets, create useful visualizations, save reusable workspaces and collections, and export data for further Python research.

The priority is to establish a reliable foundation and deliver a working visualization quickly, then expand based on actual use.
