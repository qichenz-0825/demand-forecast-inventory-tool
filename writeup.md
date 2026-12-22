# Case study write-up: AI-assisted demand forecast and inventory exception tool

**Problem.** A weekly SKU forecast is often built by hand in a spreadsheet as "same week last year." That is slow, applies one formula to every SKU, and gives no early warning when on-hand stock no longer matches expected demand.

**What I built.** A Python tool, built with Claude Code, that takes two years of weekly unit sales for 12 outdoor and storage SKUs (made-up sample data). For each SKU it compares five forecasting methods, picks one, forecasts the next 8 weeks, and converts on-hand stock into weeks of cover to flag stockout and overstock risks. It then sends its results to Claude through the Claude API, which writes a short S&OP note for the planner: what the risk is, how many units close the gap, and which forecasts to double-check.

**How I checked the results.** My first version chose each SKU's method on the same 12 weeks I used to score it, and showed a 14% gain. When I re-ran it on 30 regenerated datasets with an honest split, the gain disappeared, so I rebuilt the validation: weeks 1–80 fit the models, weeks 81–92 select the method, and weeks 93–104 only score it. I report WAPE and bias per SKU against the spreadsheet baseline. For the AI-written note, the tool checks every number in it against its own outputs and prints a warning for any it cannot trace.

**What changed.** Holdout error fell from 23.0% to 16.7% WAPE, 27% lower. The tool was better on 8 SKUs and worse on 3. Across 30 regenerated datasets it beat the baseline every time (15.0% vs 23.1%). The run flags two exceptions, one SKU at 2.3 weeks of cover and one at 19.1, and takes seconds instead of a manual spreadsheet pass. These are sample-data results; real gains would need the same test on real sales history.
