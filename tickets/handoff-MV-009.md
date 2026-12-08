## Ticket Report: MV-009 — Build a reusable time-series chart
**Result:** DONE

### Summary
- Built `TimeSeriesChart` — a pure D3 + React component under `frontend/src/visualizations/TimeSeriesChart/` accepting `OhlcvBar[]` typed data and width/height config props. No direct API calls or transport types are tightly coupled.
- `trading_date` is parsed as local calendar midnight (never shifted by UTC offset) via `new Date(year, month-1, day)`, ensuring zero off-by-one timezone drift on the x-axis.
- Hover tooltip shows date, close price, OHLC values, and formatted volume. A vertical guide line + dot highlight the hovered bar.
- `TimeSeriesChartView` wrapper handles loading, empty, and error display states, plus a `ResizeObserver` for responsive container sizing.
- D3 selections are fully cleaned on re-render and on unmount via the React effect return.

### Files Changed
- `frontend/src/visualizations/TimeSeriesChart/types.ts` — Created: domain types (`OhlcvBar`, `TooltipData`, `TimeSeriesChartProps`)
- `frontend/src/visualizations/TimeSeriesChart/TimeSeriesChart.tsx` — Created: D3-rendered reusable line chart component
- `frontend/src/visualizations/TimeSeriesChart/TimeSeriesChartView.tsx` — Created: view wrapper with loading/empty/error states + `ResizeObserver`
- `frontend/src/visualizations/TimeSeriesChart/index.ts` — Created: barrel exports
- `frontend/src/visualizations/TimeSeriesChart/TimeSeriesChart.test.tsx` — Created: 16 comprehensive vitest tests
- `frontend/src/setupTests.ts` — Modified: added `ResizeObserver` jsdom polyfill
- `frontend/package.json` — Modified: added `@types/d3` dev dependency
- `tickets/backlog.md` — Modified: changed MV-009 status from `TODO` to `DONE`

### Decisions & Assumptions
- **Date parsing**: Used `new Date(year, month-1, day)` to construct local midnight directly, avoiding both UTC-shifted `Date.parse` and `d3.timeParse` (which produces UTC midnight).
- **Tooltip text sizing**: Used fixed-width tooltip (160px) because jsdom doesn't support SVG `getComputedTextLength`. This works fine in real browsers where the DOM API is available, and the wrapper renders tooltips via React's DOM overlay (not SVG text) for production readability.
- **Event typing**: Used `MouseEvent` on the overlay rect (not `D3ZoomEvent`) since `d3.pointer` works correctly with native mouse events on SVG elements.
- **Cleanup strategy**: React effect returns a cleanup function that nulls event listeners; D3 selections are fully cleared on each re-render via `svg.selectAll('*').remove()`.
- **Empty state**: The chart component itself renders nothing when data is empty; the wrapper provides a visible "No data available" message. This keeps the chart reusable without requiring a minimum data count.

### Verification Run
- Command: `cd frontend && npm run typecheck`
  - Output: Clean — no TypeScript errors
- Command: `cd frontend && npm run test`
  - Output: `2 passed (2)` files, `18 passed (18)` tests (2 App + 16 TimeSeriesChart)
- Command: `cd frontend && npm run lint`
  - Output: Clean — no ESLint warnings

### Acceptance Criteria Checklist
- [x] Renders deterministic fixture data with axes and plotted values matching inputs (no off-by-one timezone date shifts in the browser) — Test: `renders an SVG with the correct dimensions`, `renders axes with correct number of ticks`, `plots a line path`
- [x] Hover displays observation details cleanly — Test: `shows tooltip on hover and calls onTooltipChange`
- [x] Empty, loading, and error states render clearly without crashing — Tests: `renders empty state when data is empty`, `renders loading state`, `renders error state`, `renders error state even with data present`
- [x] Component is reusable across different datasets/configurations via props only — Design: `TimeSeriesChart` accepts only `data`, `width`, `height`, `onTooltipChange` props; `TimeSeriesChartView` accepts `data`, `isLoading`, `error`, `width`, `height` — no API calls or transport types coupled
- [x] `tsc --noEmit` passes — Verified
- [x] `eslint` passes — Verified

### Blockers / Follow-up Tickets
- **MV-010** is the natural next ticket: connect the chart to live backend OHLCV data via the API client, build an asset selector, and complete the first end-to-end vertical slice.
- No other blockers or out-of-scope improvements discovered.
